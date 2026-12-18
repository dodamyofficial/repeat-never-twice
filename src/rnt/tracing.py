"""Sentry Agent Tracing for Repeat Never Twice (manual OpenTelemetry GenAI spans).

Tracing is opt-in: ``init_tracing()`` only turns it on when a DSN is given or
``SENTRY_DSN`` is set in the environment. Without a DSN every helper below is a
no-op, so the test suite and offline runs never send anything.

What one traced ticket run looks like in Sentry (AI Spans / waterfall)::

    invoke_agent Repeat Never Twice          sentry.op = gen_ai.invoke_agent
    ├── chat rnt-deterministic-v1            sentry.op = gen_ai.chat      (triage)
    ├── execute_tool context_search          sentry.op = gen_ai.execute_tool
    ├── chat rnt-deterministic-v1            sentry.op = gen_ai.chat      (specialist)
    └── chat rnt-deterministic-v1            sentry.op = gen_ai.chat      (qa)

Every span of one ticket run shares a ``gen_ai.conversation.id`` so Sentry's
Conversations view can replay the exchange (the agents are not a chat UI, but
the triage -> search -> specialist -> QA turn is exactly one conversation).

The three agents run a deterministic scripted model (``rnt-deterministic-v1``),
which is what keeps the benchmark reproducible for $0.  The token counts below
come from the same proxy tokenizer the benchmark reports
(``rnt.tokens.estimate_tokens``); Sentry shows them in the Models / AI Agents
dashboards next to real latency measured around each call.
"""
from __future__ import annotations

import json
import os
from contextlib import contextmanager
from typing import Any, Iterator

MODEL_ID = "rnt-deterministic-v1"
PROVIDER_NAME = "rnt-local"
PIPELINE_NAME = "repeat-never-twice"
AGENT_ROOT = "Repeat Never Twice"

# Set by init_tracing(); read by the span helpers.
_enabled = False
_sdk: Any = None
_run_name = "default"
_current_arm = ""

_TOOL_DESCRIPTIONS = {
    "context_search": (
        "Meko shared memory search: returns the closest approved resolution cards, "
        "collective memories and past conversation hits in one call."
    ),
    "local_archive_scan": (
        "No-memory baseline: grep the local past-ticket archive and keep the newest "
        "entries that fit the prompt budget."
    ),
}


def init_tracing(dsn: str | None = None, *, run_name: str | None = None,
                 environment: str | None = None) -> bool:
    """Turn on Sentry Agent Tracing. Returns True when traces will be shipped.

    ``run_name`` labels this measurement run (for example ``before-fix`` or
    ``after-fix``); it becomes the Sentry environment and the ``rnt.run``
    attribute on every span so the two runs can be filtered apart.
    """
    global _enabled, _sdk, _run_name
    try:
        import sentry_sdk
    except ImportError:  # pragma: no cover - sentry-sdk is in requirements.txt
        _enabled = False
        return False

    dsn = dsn if dsn is not None else os.environ.get("SENTRY_DSN", "")
    if not dsn:
        _enabled = False
        return False

    _run_name = run_name or os.environ.get("RNT_TRACE_RUN", "default")
    env = environment or os.environ.get("RNT_TRACE_ENV", _run_name)
    sentry_sdk.init(
        dsn=dsn,
        environment=env,
        release="repeat-never-twice@1.0",
        traces_sample_rate=1.0,
        data_collection={"gen_ai": {"inputs": True, "outputs": True}},
        auto_session_tracking=False,
    )
    _sdk = sentry_sdk
    _enabled = True
    return True


def is_enabled() -> bool:
    return _enabled


def disable_tracing() -> None:
    """Turn tracing off again (used by tests)."""
    global _enabled, _sdk
    _enabled = False
    _sdk = None


class _NoopHandle:
    """Handle returned when tracing is off; every method is a no-op."""

    def set_attribute(self, *_args: Any, **_kwargs: Any) -> None:
        pass

    def set_attributes(self, *_args: Any, **_kwargs: Any) -> None:
        pass

    def set_status_error(self, *_args: Any, **_kwargs: Any) -> None:
        pass

    def finish(self, *_args: Any, **_kwargs: Any) -> None:
        pass


def _msg(role: str, text: str) -> str:
    return json.dumps(
        [{"role": role, "parts": [{"type": "text", "content": text}]}],
        ensure_ascii=False,
    )


class ChatHandle(_NoopHandle):
    """A ``gen_ai.chat`` span that gets its completion attributes on finish()."""

    def __init__(self, span: Any, prompt: str):
        self._span = span
        self._prompt = prompt

    def set_attribute(self, key: str, value: Any) -> None:
        self._span.set_attribute(key, value)

    def finish(self, completion: str, *, output: dict[str, Any] | None = None) -> None:
        from .tokens import estimate_tokens

        input_tokens = estimate_tokens(self._prompt)
        output_tokens = estimate_tokens(completion)
        self._span.set_attribute("gen_ai.response.model", MODEL_ID)
        self._span.set_attribute("gen_ai.response.finish_reasons", json.dumps(["stop"]))
        self._span.set_attribute("gen_ai.output.messages", _msg("assistant", completion))
        self._span.set_attribute("gen_ai.usage.input_tokens", input_tokens)
        self._span.set_attribute("gen_ai.usage.output_tokens", output_tokens)
        self._span.set_attribute("gen_ai.usage.total_tokens", input_tokens + output_tokens)
        if output is not None:
            self._span.set_attribute("rnt.output_json", json.dumps(output, ensure_ascii=False))

    def set_status_error(self, exc: BaseException) -> None:
        self._span.status = "error"
        self._span.set_attribute("error.type", type(exc).__name__)


class ToolHandle(_NoopHandle):
    """A ``gen_ai.execute_tool`` span; the caller records its result."""

    def __init__(self, span: Any):
        self._span = span

    def set_attribute(self, key: str, value: Any) -> None:
        self._span.set_attribute(key, value)

    def finish(self, result: Any) -> None:
        text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
        # Keep the stored result readable but bounded; the full payload stays in the
        # agent's own cache/log.
        self._span.set_attribute("gen_ai.tool.call.result", text[:12000])

    def set_status_error(self, exc: BaseException) -> None:
        self._span.status = "error"
        self._span.set_attribute("error.type", type(exc).__name__)
        self._span.set_attribute("sentry.status.message", repr(exc)[:500])


class RunHandle(_NoopHandle):
    """The root ``gen_ai.invoke_agent`` span for one ticket run."""

    def __init__(self, span: Any):
        self._span = span

    def set_attribute(self, key: str, value: Any) -> None:
        self._span.set_attribute(key, value)

    def finish(self, answer: str, *, outcome: str | None = None,
               resolution_code: str | None = None) -> None:
        self._span.set_attribute("gen_ai.output.messages", _msg("assistant", answer))
        if outcome is not None:
            self._span.set_attribute("rnt.outcome", outcome)
        if resolution_code is not None:
            self._span.set_attribute("rnt.resolution_code", resolution_code)


@contextmanager
def run_trace(arm: str, ticket_id: str, *, input_text: str = "") -> Iterator[RunHandle]:
    """Root span for one ticket run + its conversation id."""
    if not _enabled:
        yield _NoopHandle()
        return

    global _current_arm
    conversation_id = f"rnt-{_run_name}-{arm}-{ticket_id}"
    previous_arm = _current_arm
    _current_arm = arm
    # Each ticket run is its own trace: without a fresh propagation context every
    # top-level span in the process would share the first trace id.
    _sdk.new_trace()
    _sdk.ai.set_conversation_id(conversation_id)
    attributes: dict[str, Any] = {
        "sentry.op": "gen_ai.invoke_agent",
        "gen_ai.operation.name": "invoke_agent",
        "gen_ai.agent.name": AGENT_ROOT,
        "gen_ai.pipeline.name": PIPELINE_NAME,
        "gen_ai.conversation.id": conversation_id,
        "rnt.arm": arm,
        "rnt.ticket_id": ticket_id,
        "rnt.run": _run_name,
        "sentry.origin": "auto.ai.rnt.tracing",
    }
    if input_text:
        attributes["gen_ai.input.messages"] = _msg("user", input_text)
    try:
        with _sdk.start_span(name=f"invoke_agent {AGENT_ROOT}", attributes=attributes) as span:
            handle = RunHandle(span)
            try:
                yield handle
            except Exception as exc:
                span.status = "error"
                span.set_attribute("error.type", type(exc).__name__)
                raise
    finally:
        _sdk.get_current_scope().remove_conversation_id()
        _current_arm = previous_arm


@contextmanager
def chat_span(agent: str, step: str, prompt: str, *,
              system_instructions: str = "") -> Iterator[ChatHandle]:
    """A ``gen_ai.chat`` span around one model call."""
    if not _enabled:
        yield _NoopHandle()
        return

    # Sentry wants the system prompt in gen_ai.system_instructions, not repeated
    # inside the first user message.
    user_text = prompt
    if system_instructions and prompt.startswith(system_instructions):
        user_text = prompt[len(system_instructions):].lstrip("\n")

    attributes: dict[str, Any] = {
        "sentry.op": "gen_ai.chat",
        "gen_ai.operation.name": "chat",
        "gen_ai.provider.name": PROVIDER_NAME,
        "gen_ai.request.model": MODEL_ID,
        "gen_ai.agent.name": agent,
        "gen_ai.pipeline.name": PIPELINE_NAME,
        "gen_ai.input.messages": _msg("user", user_text),
        "rnt.step": step,
        "rnt.arm": _current_arm,
        "rnt.run": _run_name,
        "sentry.origin": "auto.ai.rnt.tracing",
    }
    if system_instructions:
        attributes["gen_ai.system_instructions"] = system_instructions
    with _sdk.start_span(name=f"chat {MODEL_ID}", attributes=attributes) as span:
        handle = ChatHandle(span, prompt)
        try:
            yield handle
        except Exception as exc:
            handle.set_status_error(exc)
            raise


@contextmanager
def tool_span(agent: str, tool: str, arguments: dict[str, Any], *,
              cache_hit: bool | None = None) -> Iterator[ToolHandle]:
    """A ``gen_ai.execute_tool`` span around one tool execution."""
    if not _enabled:
        yield _NoopHandle()
        return

    attributes: dict[str, Any] = {
        "sentry.op": "gen_ai.execute_tool",
        "gen_ai.operation.name": "execute_tool",
        "gen_ai.agent.name": agent,
        "gen_ai.tool.name": tool,
        "gen_ai.tool.description": _TOOL_DESCRIPTIONS.get(tool, tool),
        "gen_ai.tool.call.arguments": json.dumps(arguments, ensure_ascii=False)[:4000],
        "gen_ai.pipeline.name": PIPELINE_NAME,
        "rnt.arm": _current_arm,
        "rnt.run": _run_name,
        "sentry.origin": "auto.ai.rnt.tracing",
    }
    if cache_hit is not None:
        attributes["rnt.cache_hit"] = bool(cache_hit)
    with _sdk.start_span(name=f"execute_tool {tool}", attributes=attributes) as span:
        handle = ToolHandle(span)
        try:
            yield handle
        except Exception as exc:
            handle.set_status_error(exc)
            raise
