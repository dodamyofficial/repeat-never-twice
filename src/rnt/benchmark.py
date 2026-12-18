"""Benchmark driver: run the three arms over the 12 recurring root causes."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from . import tracing
from .cards import format_card
from .config import (AGENT_QA, AGENT_TRIAGE, BASELINE_CONTEXT_WINDOW,
                     BASELINE_FULL_CONTEXT_WINDOW, DATAPACK_ID, HUMAN_APPROVER,
                     RESULTS_DIR, STATE_FILE)
from .dataset import RootCause, Ticket, load_handbook
from .meko import MekoClient
from .meko_setup import ensure_benchmark_conversation
from .metrics import aggregate, to_markdown
from .models import DeterministicModel
from .pipeline import (RunResult, run_baseline, run_first_time,
                       run_with_memory)
from .state import load_state, now_kst, save_state


def _archive_cards(tickets: list[Ticket], causes: dict[str, RootCause]) -> dict[str, str]:
    """Approved answers as they would exist in a past-ticket archive."""
    out: dict[str, str] = {}
    for t in tickets:
        if t.gold.get("answer_ko"):
            out[t.id] = format_card(t, causes[t.root_cause], HUMAN_APPROVER)
    return out


def _push_usage(client: MekoClient, conversation_id: str, run: RunResult,
                datapack_id: str = DATAPACK_ID) -> None:
    client.call_tool("track_token_usage", {
        "conversation_id": conversation_id,
        "name": f"RNT LLM Response — {run.arm}",
        "input_tokens": run.input_tokens,
        "output_tokens": run.output_tokens,
        "total_tokens": run.input_tokens + run.output_tokens,
        "model": "rnt-deterministic-v1",
        "datapack_id": datapack_id,
    }, trace=False)


def _push_trace(client: MekoClient, conversation_id: str, ticket: Ticket,
                run: RunResult) -> None:
    reused = run.resolution_code or "none"
    client.call_tool("conversation_add_message", {
        "conversation_id": conversation_id,
        "agent_id": "rnt-orchestrator",
        "input": f"[{ticket.id}] {ticket.title}\n{ticket.body}",
        "output": run.answer,
        "reasoning": (f"Triage -> Meko context_search -> specialist reused approved resolution "
                      f"{reused} -> QA {run.outcome}."),
        "plan": ["Classify the ticket", "Search shared memory with Meko",
                 "Reuse the approved resolution card", "Run the QA check"],
        "metadata": json.dumps({"ticket_id": ticket.id, "resolution_code": reused,
                                "outcome": run.outcome, "correct": run.correct,
                                "tokens_in": run.input_tokens, "tokens_out": run.output_tokens}),
        "datapack_id": DATAPACK_ID,
    }, trace=False)


def run_benchmark(client: MekoClient, *, use_cache: bool = True,
                  push_to_meko: bool = True, push_traces: bool = False,
                  state_path: Path | str = STATE_FILE,
                  results_dir: Path | str = RESULTS_DIR) -> dict[str, Any]:
    # Sentry Agent Tracing is opt-in: set SENTRY_DSN (and RNT_TRACE_RUN to label the
    # run, e.g. before-fix / after-fix) to ship the spans of this benchmark.
    if os.environ.get("SENTRY_DSN") and not tracing.is_enabled():
        tracing.init_tracing()
    tickets = __import__("rnt.dataset", fromlist=["load_tickets"]).load_tickets()
    causes = __import__("rnt.dataset", fromlist=["load_root_causes"]).load_root_causes()
    handbook = load_handbook()
    model = DeterministicModel(causes)

    state = load_state(state_path)
    repeats = [t for t in tickets if t.is_repeat]
    seeds = [t for t in tickets if not t.is_repeat and causes[t.root_cause].recurring]

    results_dir = Path(results_dir)
    results_dir.mkdir(parents=True, exist_ok=True)

    runs: list[RunResult] = []
    # ---- 1. baseline (no Meko): 8k window + 32k window -------------------
    cards = _archive_cards(tickets, causes)
    for t in repeats:
        archive = [x for x in tickets if x.created_at < t.created_at and x.id != t.id]
        runs.append(run_baseline(t, model, archive, cards, handbook,
                                 BASELINE_CONTEXT_WINDOW))
    for t in repeats:
        archive = [x for x in tickets if x.created_at < t.created_at and x.id != t.id]
        r = run_baseline(t, model, archive, cards, handbook,
                         BASELINE_FULL_CONTEXT_WINDOW)
        r.arm = "baseline_full"
        runs.append(r)
    # a small hosted model window (4k): the archive no longer fits and drops the old fixes
    for t in repeats:
        archive = [x for x in tickets if x.created_at < t.created_at and x.id != t.id]
        r = run_baseline(t, model, archive, cards, handbook, 4000)
        r.arm = "baseline_4k"
        runs.append(r)

    # ---- 2. first time: day-0 datapack (handbook only) --------------------
    day0 = state.get("day0_datapack_id")
    if day0:
        ft_conv = ensure_benchmark_conversation(client, state, "first_time")
        for t in seeds:
            runs.append(run_first_time(t, model, client, ft_conv,
                                       datapack_id=day0, use_cache=use_cache))

    # ---- 3. with memory: the main datapack (promoted card + KB docs) ------
    wm_conv = ensure_benchmark_conversation(client, state, "with_memory")
    for t in repeats:
        runs.append(run_with_memory(t, model, client, wm_conv, use_cache=use_cache))

    # ---- 4. push token usage + conversation traces to Meko ----------------
    if push_to_meko:
        convs = state.get("benchmark_conversations", {})
        for r in runs:
            arm_key = "with_memory" if r.arm == "with_memory" else (
                "first_time" if r.arm == "first_time" else "baseline")
            if arm_key in convs:
                _push_usage(client, convs[arm_key], r)
        if push_traces and "with_memory" in convs:
            pushed = set(state.get("trace_pushed_tickets", []))
            for r in runs:
                if r.arm == "with_memory" and r.ticket_id not in pushed:
                    _push_trace(client, convs["with_memory"],
                                next(t for t in tickets if t.id == r.ticket_id), r)
                    pushed.add(r.ticket_id)
            state["trace_pushed_tickets"] = sorted(pushed)
    save_state(state, state_path)

    # ---- 5. write results --------------------------------------------------
    by_arm: dict[str, list[RunResult]] = {}
    for r in runs:
        by_arm.setdefault(r.arm, []).append(r)
    arms = {arm: aggregate(rs) for arm, rs in by_arm.items()}

    payload = {
        "generated_at": now_kst(),
        "datapack_id": DATAPACK_ID,
        "day0_datapack_id": day0,
        "dataset": {"tickets": len(tickets), "repeats": len(repeats),
                    "seeds": len(seeds),
                    "one_off": sum(1 for t in tickets
                                   if not causes[t.root_cause].recurring)},
        "arms": arms,
        "runs": [r.to_dict() for r in runs],
    }
    (results_dir / "benchmark.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    (results_dir / "benchmark.md").write_text(to_markdown(payload), encoding="utf-8")
    return payload
