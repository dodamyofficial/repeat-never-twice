"""Tests for the manual Sentry Agent Tracing spans (no network is touched)."""
from __future__ import annotations

import json

import sentry_sdk
from sentry_sdk.transport import Transport

from rnt import tracing
from rnt.dataset import load_root_causes, load_tickets
from rnt.models import DeterministicModel
from rnt.pipeline import run_baseline, run_with_memory

from fakes import FakeMeko, cards_for_seeds


class _CapturingTransport(Transport):
    spans: list[dict] = []

    def capture_envelope(self, envelope):
        for item in envelope.items:
            if item.headers.get("type") != "span":
                continue
            for span in (item.payload.json.get("items") or []):
                _CapturingTransport.spans.append(span)

    def flush(self, timeout, callback=None):
        pass


def _start() -> None:
    _CapturingTransport.spans = []
    sentry_sdk.init(
        dsn="https://public@o1.ingest.us.sentry.io/1",
        traces_sample_rate=1.0,
        environment="pytest",
        transport=_CapturingTransport,
        data_collection={"gen_ai": {"inputs": True, "outputs": True}},
        auto_session_tracking=False,
    )
    tracing._enabled = True
    tracing._sdk = sentry_sdk
    tracing._run_name = "pytest"


def _stop() -> None:
    tracing.disable_tracing()
    sentry_sdk.init(dsn=None)


def _attrs(span: dict) -> dict:
    return {k: v["value"] for k, v in span.get("attributes", {}).items()}


def test_tracing_is_off_without_a_dsn(monkeypatch):
    monkeypatch.delenv("SENTRY_DSN", raising=False)
    assert tracing.init_tracing() is False
    assert tracing.is_enabled() is False


def test_with_memory_run_emits_agent_chat_and_tool_spans():
    _start()
    try:
        tickets = load_tickets()
        causes = load_root_causes()
        model = DeterministicModel(causes)
        meko = FakeMeko(cards_for_seeds(tickets, causes))
        run_with_memory(tickets[28], model, meko, "conv-1")
        sentry_sdk.flush(timeout=5)
    finally:
        _stop()

    spans = _CapturingTransport.spans
    names = [s["name"] for s in spans]
    # The fake Meko does not go through MekoClient.call_tool, so no tool span here.
    assert names.count("chat rnt-deterministic-v1") == 3
    assert "invoke_agent Repeat Never Twice" in names

    root = next(s for s in spans if s["name"] == "invoke_agent Repeat Never Twice")
    root_attrs = _attrs(root)
    assert root["is_segment"] is True
    assert root_attrs["gen_ai.operation.name"] == "invoke_agent"
    assert root_attrs["rnt.arm"] == "with_memory"
    assert root_attrs["rnt.ticket_id"] == "T-029"
    assert root_attrs["gen_ai.conversation.id"] == "rnt-pytest-with_memory-T-029"

    chats = [s for s in spans if s["name"].startswith("chat ")]
    agents = [_attrs(s)["gen_ai.agent.name"] for s in chats]
    assert agents == ["triage", "specialist", "qa"]
    for span in chats:
        assert span["parent_span_id"] == root["span_id"]
        assert span["trace_id"] == root["trace_id"]
        attrs = _attrs(span)
        assert attrs["sentry.op"] == "gen_ai.chat"
        assert attrs["gen_ai.request.model"] == tracing.MODEL_ID
        assert attrs["gen_ai.usage.input_tokens"] > 0
        assert attrs["gen_ai.usage.output_tokens"] > 0
        assert attrs["gen_ai.conversation.id"] == "rnt-pytest-with_memory-T-029"
        messages = json.loads(attrs["gen_ai.input.messages"])
        assert messages[0]["role"] == "user"
        assert messages[0]["parts"][0]["type"] == "text"


def test_meko_tool_call_gets_execute_tool_span(monkeypatch):
    from rnt.meko import MekoClient

    _start()
    try:
        tickets = load_tickets()
        causes = load_root_causes()
        model = DeterministicModel(causes)
        cards = cards_for_seeds(tickets, causes)
        combined = "\n\n".join(cards.values())
        payload = {"match_quality": "mid", "token_savings": {"total_tokens": 1000},
                   "results": {"knowledge_base": [
                       {"chunk_text": combined, "distance": 0.21, "match_type": "hybrid"}],
                       "memory": [], "conversation": {"hits": []}}}
        client = MekoClient(api_key="test", persist_cache=False)
        monkeypatch.setattr(client, "_rpc", lambda _payload: {
            "content": [{"text": json.dumps(payload, ensure_ascii=False)}]})
        run_with_memory(tickets[28], model, client, "conv-1")
        sentry_sdk.flush(timeout=5)
    finally:
        _stop()

    spans = _CapturingTransport.spans
    root = next(s for s in spans if s["name"] == "invoke_agent Repeat Never Twice")
    tool = next(s for s in spans if s["name"] == "execute_tool context_search")
    attrs = _attrs(tool)
    assert tool["parent_span_id"] == root["span_id"]
    assert attrs["sentry.op"] == "gen_ai.execute_tool"
    assert attrs["gen_ai.agent.name"] == "triage"
    assert attrs["gen_ai.tool.name"] == "context_search"
    assert json.loads(attrs["gen_ai.tool.call.arguments"])["query"].startswith("택배")
    assert "knowledge_base" in attrs["gen_ai.tool.call.result"]
    assert attrs["rnt.cache_hit"] is False


def test_baseline_run_emits_local_archive_scan_tool_span():
    _start()
    try:
        tickets = load_tickets()
        causes = load_root_causes()
        model = DeterministicModel(causes)
        cards = cards_for_seeds(tickets, causes)
        t29 = tickets[28]
        archive = [x for x in tickets if x.created_at < t29.created_at and x.id != t29.id]
        run_baseline(t29, model, archive, cards, "POLICY " * 50, context_window=4000)
        sentry_sdk.flush(timeout=5)
    finally:
        _stop()

    spans = _CapturingTransport.spans
    tool = next(s for s in spans if s["name"] == "execute_tool local_archive_scan")
    attrs = _attrs(tool)
    assert attrs["sentry.op"] == "gen_ai.execute_tool"
    assert attrs["gen_ai.tool.name"] == "local_archive_scan"
    assert json.loads(attrs["gen_ai.tool.call.result"])["dropped_tickets"] > 0
