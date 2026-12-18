"""The three-agent pipeline and the three benchmark arms.

Arms
----
``first_time``   day-0 world: the knowledge base has the policy handbook only, no
                 approved resolution exists yet.  The specialist can't reuse a
                 card -> QA escalates to a human support lead, who approves the
                 answer and files it into shared memory.
``with_memory``  the same ticket types come back later.  Triage -> one Meko
                 ``context_search`` -> specialist reuses the approved card -> QA
                 passes.  No human touch.
``baseline``     no Meko at all: the whole past-ticket archive + handbook are
                 stuffed into the prompt up to a context-window budget.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

from . import tracing
from .cards import parse_cards
from .config import (AGENT_QA, AGENT_SPECIALIST, AGENT_TRIAGE, DATAPACK_ID,
                     HUMAN_APPROVER)
from .dataset import RootCause, Ticket
from .meko import MekoClient
from .models import DeterministicModel, ticket_block
from .tokens import estimate_tokens


# ---------------------------------------------------------------------------
# Result records
# ---------------------------------------------------------------------------
@dataclass
class Step:
    agent: str
    kind: str            # "llm" | "tool" | "human"
    name: str
    input_tokens: int = 0
    output_tokens: int = 0
    duration_ms: float = 0.0
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"agent": self.agent, "kind": self.kind, "name": self.name,
                "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                "duration_ms": round(self.duration_ms, 2), "detail": self.detail}


@dataclass
class RunResult:
    arm: str
    ticket_id: str
    steps: list[Step]
    answer: str
    resolution_code: str | None
    correct: bool
    outcome: str                 # solved | escalated | failed
    wall_ms: float
    retrieval_ms: float = 0.0
    retrieval: dict[str, Any] = field(default_factory=dict)
    autonomous_correct: bool = True

    @property
    def input_tokens(self) -> int:
        return sum(s.input_tokens for s in self.steps)

    @property
    def output_tokens(self) -> int:
        return sum(s.output_tokens for s in self.steps)

    @property
    def llm_calls(self) -> int:
        return sum(1 for s in self.steps if s.kind == "llm")

    @property
    def tool_calls(self) -> int:
        return sum(1 for s in self.steps if s.kind == "tool")

    @property
    def human_steps(self) -> int:
        return sum(1 for s in self.steps if s.kind == "human")

    def to_dict(self) -> dict[str, Any]:
        return {
            "arm": self.arm, "ticket_id": self.ticket_id,
            "steps": [s.to_dict() for s in self.steps],
            "answer": self.answer, "resolution_code": self.resolution_code,
            "correct": self.correct, "autonomous_correct": self.autonomous_correct,
            "outcome": self.outcome,
            "wall_ms": round(self.wall_ms, 2), "retrieval_ms": round(self.retrieval_ms, 2),
            "input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
            "llm_calls": self.llm_calls, "tool_calls": self.tool_calls,
            "human_steps": self.human_steps,
            "retrieval": self.retrieval,
        }


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def is_correct(ticket: Ticket, answer: str) -> bool:
    """An answer is correct when it contains every gold check term."""
    return bool(answer) and all(term in answer for term in ticket.gold["check_terms"])


def build_search_query(ticket: Ticket, triage_output: dict[str, Any]) -> str:
    return f"{ticket.title} {ticket.body} [{triage_output.get('category', '')}]"


#: Maximum KB chunks handed to the specialist.
KB_MAX_HITS = 3
#: Keep the best KB hit and only neighbours whose distance is within this ratio of it.
#: Before this filter the "closest 3" rule put 1-2 irrelevant resolution cards into every
#: specialist prompt (the second hit is 1.16-2.08x the top distance on 11 of the 12
#: repeat tickets; only T-035 is a near-tie at 1.02x).
KB_DISTANCE_MARGIN = 1.10


def context_from_search(resp: dict[str, Any], *,
                        distance_margin: float = KB_DISTANCE_MARGIN,
                        max_kb: int = KB_MAX_HITS) -> tuple[str, dict[str, Any]]:
    """Turn a Meko context_search response into the prompt context block."""
    results = resp.get("results", {}) or {}
    kb = results.get("knowledge_base") or []
    mem = results.get("memory") or []
    conv = (results.get("conversation") or {}).get("hits") or []

    # Meko's knowledge_base bucket comes back ranked by hybrid/rerank score, not by
    # cosine distance.  For short support tickets the smallest distance is the
    # cleanest signal, so we sort by distance and keep the best hit plus any
    # near-tie (distance within ``distance_margin`` of the best), capped at max_kb.
    kb_ranked = sorted(kb, key=lambda h: h.get("distance", 9.0))
    if kb_ranked:
        best = kb_ranked[0].get("distance", 9.0)
        kb_sorted = [h for h in kb_ranked
                     if h.get("distance", 9.0) <= best * distance_margin][:max_kb]
    else:
        kb_sorted = []

    blocks: list[str] = []
    for i, hit in enumerate(kb_sorted, 1):
        blocks.append(f"[KB RESULT {i} | distance {hit.get('distance', 0):.3f} | "
                      f"{hit.get('match_type', '')}]\n{hit.get('chunk_text', '')}")
    for i, hit in enumerate(mem[:3], 1):
        text = hit.get("memory") or hit.get("text") or json.dumps(hit, ensure_ascii=False)
        blocks.append(f"[MEMORY RESULT {i}]\n{text}")
    for i, hit in enumerate(conv[:2], 1):
        text = hit.get("text") or hit.get("content") or json.dumps(hit, ensure_ascii=False)
        blocks.append(f"[CONVERSATION HIT {i}]\n{text}")

    summary = {
        "match_quality": resp.get("match_quality"),
        "knowledge_base_hits": len(kb),
        "knowledge_base_kept": len(kb_sorted),
        "memory_hits": len(mem),
        "conversation_hits": len(conv),
        "top_distance": round(min((h.get("distance", 9) for h in kb), default=None), 4)
        if kb else None,
        "token_savings": (resp.get("token_savings") or {}).get("total_tokens"),
    }
    return "\n\n".join(blocks), summary


def format_archive_entry(ticket: Ticket, card_text: str | None) -> str:
    """One past-ticket entry as it would sit in a no-memory prompt archive."""
    answer = f"팀 확정 답변:\n{card_text}" if card_text else "확정 답변 없음(미해결/단발 문의)"
    return (
        f"[PAST TICKET {ticket.id}] {ticket.created_at[:10]} | category {ticket.category}\n"
        f"제목: {ticket.title}\n본문: {ticket.body}\n{answer}"
    )


def build_archive_context(tickets_before: list[Ticket], handbook: str,
                          cards: dict[str, str], budget_tokens: int) -> tuple[str, dict[str, Any]]:
    """Stuff the handbook + past tickets into a prompt up to ``budget_tokens``.

    Newest tickets are added first (a chat window keeps the most recent turns).
    Returns the context block and what actually fitted.
    """
    parts: list[str] = []
    used = 0
    included: list[str] = []
    dropped: list[str] = []

    handbook_block = f"[POLICY HANDBOOK — ENGLISH]\n{handbook}"
    hb_tokens = estimate_tokens(handbook_block) + 4
    if hb_tokens <= budget_tokens:
        parts.append(handbook_block)
        used += hb_tokens
    else:
        # Even the handbook does not fit: truncate it at the budget.
        cut = handbook_block[: max(0, budget_tokens * 2)]
        parts.append(cut)
        used += estimate_tokens(cut) + 4

    entries: list[tuple[Ticket, str]] = []
    for t in sorted(tickets_before, key=lambda x: x.created_at, reverse=True):
        entry = format_archive_entry(t, cards.get(t.id))
        entries.append((t, entry))

    for t, entry in entries:
        cost = estimate_tokens(entry) + 4
        if used + cost <= budget_tokens:
            parts.append(entry)
            used += cost
            included.append(t.id)
        else:
            dropped.append(t.id)

    context = "\n\n".join(parts)
    return context, {"budget_tokens": budget_tokens, "used_tokens": estimate_tokens(context),
                     "included_tickets": len(included), "dropped_tickets": len(dropped),
                     "included": included, "dropped": dropped}


# ---------------------------------------------------------------------------
# Arm 1 — With Memory (Meko context_search, approved card reused)
# ---------------------------------------------------------------------------
def run_with_memory(ticket: Ticket, model: DeterministicModel, meko: MekoClient,
                    conversation_id: str, *, use_cache: bool = True) -> RunResult:
    steps: list[Step] = []
    t_start = time.perf_counter()
    retrieval_ms = 0.0
    retrieval: dict[str, Any] = {}

    with tracing.run_trace("with_memory", ticket.id,
                           input_text=f"[{ticket.id}] {ticket.title}\n{ticket.body}") as run_sp:
        # 1. triage — short prompt, no context yet
        t0 = time.perf_counter()
        tr = model.triage(ticket)
        steps.append(Step(AGENT_TRIAGE, "llm", "triage", tr.input_tokens, tr.output_tokens,
                          (time.perf_counter() - t0) * 1000, {"output": tr.output}))

        # 2. one Meko context_search — memory + knowledge base + conversations
        query = build_search_query(ticket, tr.output)
        t0 = time.perf_counter()
        resp = meko.call_json("context_search", {
            "query": query, "conversation_id": conversation_id,
            "datapack_id": DATAPACK_ID, "agent_id": AGENT_TRIAGE, "limit": 5,
        }, cache=True, use_cache=use_cache)
        retrieval_ms = (time.perf_counter() - t0) * 1000
        context, retrieval = context_from_search(resp)
        retrieval["query"] = query
        retrieval["cached"] = meko.stats["cached"] > 0 and retrieval_ms < 5
        steps.append(Step(AGENT_TRIAGE, "tool", "context_search", duration_ms=retrieval_ms,
                          detail={"match_quality": retrieval["match_quality"],
                                  "knowledge_base_hits": retrieval["knowledge_base_hits"],
                                  "memory_hits": retrieval["memory_hits"],
                                  "conversation_hits": retrieval["conversation_hits"],
                                  "token_savings": retrieval["token_savings"]}))

        # 3. specialist — prompt is just the retrieved snippets + the ticket
        t0 = time.perf_counter()
        sp = model.specialist(ticket, context, tr.output)
        steps.append(Step(AGENT_SPECIALIST, "llm", "specialist", sp.input_tokens, sp.output_tokens,
                          (time.perf_counter() - t0) * 1000, {"output": sp.output}))

        # 4. QA
        cited = _find_card(context, sp.output.get("resolution_code"), sp.output.get("cited_ticket"))
        t0 = time.perf_counter()
        qa = model.qa(ticket, sp.output, cited)
        steps.append(Step(AGENT_QA, "llm", "qa", qa.input_tokens, qa.output_tokens,
                          (time.perf_counter() - t0) * 1000, {"output": qa.output}))

        if qa.output.get("verdict") == "REWORK":
            t0 = time.perf_counter()
            sp = model.specialist(ticket, context, tr.output, trace_step="specialist-rework")
            steps.append(Step(AGENT_SPECIALIST, "llm", "specialist-rework",
                              sp.input_tokens, sp.output_tokens,
                              (time.perf_counter() - t0) * 1000, {"output": sp.output}))
            cited = _find_card(context, sp.output.get("resolution_code"), sp.output.get("cited_ticket"))
            t0 = time.perf_counter()
            qa = model.qa(ticket, sp.output, cited, trace_step="qa-recheck")
            steps.append(Step(AGENT_QA, "llm", "qa-recheck", qa.input_tokens, qa.output_tokens,
                              (time.perf_counter() - t0) * 1000, {"output": qa.output}))

        answer = sp.output.get("answer", "")
        correct = is_correct(ticket, answer)
        verdict = qa.output.get("verdict")
        outcome = "solved" if verdict == "PASS" and correct else (
            "escalated" if verdict == "ESCALATE" else "failed")
        run_sp.finish(answer, outcome=outcome, resolution_code=sp.output.get("resolution_code"))
    return RunResult("with_memory", ticket.id, steps, answer,
                     sp.output.get("resolution_code"), correct, outcome,
                     (time.perf_counter() - t_start) * 1000, retrieval_ms, retrieval,
                     autonomous_correct=correct)


def _find_card(context: str, resolution_code: str | None, cited_ticket: str | None):
    if not resolution_code:
        return None
    for card in parse_cards(context):
        if card.resolution_code == resolution_code and (
                cited_ticket is None or card.ticket_id == cited_ticket):
            return card
    return None


# ---------------------------------------------------------------------------
# Arm 2 — First time (day 0: handbook only, human escalation)
# ---------------------------------------------------------------------------
def run_first_time(ticket: Ticket, model: DeterministicModel, meko: MekoClient,
                   conversation_id: str, *, datapack_id: str,
                   use_cache: bool = True) -> RunResult:
    steps: list[Step] = []
    t_start = time.perf_counter()
    retrieval_ms = 0.0
    retrieval: dict[str, Any] = {}

    with tracing.run_trace("first_time", ticket.id,
                           input_text=f"[{ticket.id}] {ticket.title}\n{ticket.body}") as run_sp:
        t0 = time.perf_counter()
        tr = model.triage(ticket)
        steps.append(Step(AGENT_TRIAGE, "llm", "triage", tr.input_tokens, tr.output_tokens,
                          (time.perf_counter() - t0) * 1000, {"output": tr.output}))

        query = build_search_query(ticket, tr.output)
        t0 = time.perf_counter()
        resp = meko.call_json("context_search", {
            "query": query, "conversation_id": conversation_id,
            "datapack_id": datapack_id, "agent_id": AGENT_TRIAGE, "limit": 5,
        }, cache=True, use_cache=use_cache)
        retrieval_ms = (time.perf_counter() - t0) * 1000
        context, retrieval = context_from_search(resp)
        retrieval["query"] = query
        retrieval["day0_datapack"] = datapack_id
        steps.append(Step(AGENT_TRIAGE, "tool", "context_search", duration_ms=retrieval_ms,
                          detail={"match_quality": retrieval["match_quality"],
                                  "knowledge_base_hits": retrieval["knowledge_base_hits"]}))

        t0 = time.perf_counter()
        sp = model.specialist(ticket, context, tr.output)
        steps.append(Step(AGENT_SPECIALIST, "llm", "specialist", sp.input_tokens, sp.output_tokens,
                          (time.perf_counter() - t0) * 1000, {"output": sp.output}))

        cited = _find_card(context, sp.output.get("resolution_code"), sp.output.get("cited_ticket"))
        t0 = time.perf_counter()
        qa = model.qa(ticket, sp.output, cited)
        steps.append(Step(AGENT_QA, "llm", "qa", qa.input_tokens, qa.output_tokens,
                          (time.perf_counter() - t0) * 1000, {"output": qa.output}))

        verdict = qa.output.get("verdict")
        autonomous_correct = is_correct(ticket, sp.output.get("answer", ""))
        if verdict == "ESCALATE":
            # a human support lead answers and approves the fix; that answer is the
            # approved template that gets promoted to Meko (see meko_setup.py).
            answer = ticket.gold.get("answer_ko", "")
            steps.append(Step(HUMAN_APPROVER, "human", "escalation_review", 0, 0, 0.0,
                              {"resolution_code": ticket.gold["resolution_code"],
                               "approved": True, "filed_as": f"resolution_{ticket.id}_"
                                                              f"{ticket.root_cause}.md"}))
        else:
            answer = sp.output.get("answer", "")

        correct = is_correct(ticket, answer)
        outcome = "escalated" if verdict == "ESCALATE" else ("solved" if correct else "failed")
        run_sp.finish(answer, outcome=outcome,
                      resolution_code=ticket.gold["resolution_code"] if verdict == "ESCALATE"
                      else sp.output.get("resolution_code"))
    return RunResult("first_time", ticket.id, steps, answer,
                     ticket.gold["resolution_code"] if verdict == "ESCALATE"
                     else sp.output.get("resolution_code"),
                     correct, outcome, (time.perf_counter() - t_start) * 1000,
                     retrieval_ms, retrieval, autonomous_correct)


# ---------------------------------------------------------------------------
# Arm 3 — Baseline (no Meko; archive stuffed into the prompt)
# ---------------------------------------------------------------------------
def run_baseline(ticket: Ticket, model: DeterministicModel, archive: list[Ticket],
                 cards: dict[str, str], handbook: str,
                 context_window: int = 8000) -> RunResult:
    steps: list[Step] = []
    t_start = time.perf_counter()
    arm_label = f"baseline-{context_window // 1000}k"

    with tracing.run_trace(arm_label, ticket.id,
                           input_text=f"[{ticket.id}] {ticket.title}\n{ticket.body}") as run_sp:
        with tracing.tool_span("triage", "local_archive_scan",
                               {"archive_tickets": len(archive),
                                "context_window": context_window}) as tool_sp:
            archive_context, retrieval = build_archive_context(archive, handbook, cards,
                                                               context_window)
            tool_sp.finish({"included_tickets": retrieval["included_tickets"],
                            "dropped_tickets": retrieval["dropped_tickets"],
                            "used_tokens": retrieval["used_tokens"]})

        # "local archive scan" — the no-memory agent greps its own archive file
        t0 = time.perf_counter()
        steps.append(Step(AGENT_TRIAGE, "tool", "local_archive_scan", 0, 0,
                          (time.perf_counter() - t0) * 1000,
                          {"included_tickets": retrieval["included_tickets"],
                           "dropped_tickets": retrieval["dropped_tickets"]}))

        t0 = time.perf_counter()
        tr = model.triage(ticket, archive_context)
        steps.append(Step(AGENT_TRIAGE, "llm", "triage", tr.input_tokens, tr.output_tokens,
                          (time.perf_counter() - t0) * 1000, {"output": tr.output}))

        t0 = time.perf_counter()
        sp = model.specialist(ticket, archive_context, tr.output)
        steps.append(Step(AGENT_SPECIALIST, "llm", "specialist", sp.input_tokens, sp.output_tokens,
                          (time.perf_counter() - t0) * 1000, {"output": sp.output}))

        cited = _find_card(archive_context, sp.output.get("resolution_code"),
                           sp.output.get("cited_ticket"))
        t0 = time.perf_counter()
        qa = model.qa(ticket, sp.output, cited)
        steps.append(Step(AGENT_QA, "llm", "qa", qa.input_tokens, qa.output_tokens,
                          (time.perf_counter() - t0) * 1000, {"output": qa.output}))

        verdict = qa.output.get("verdict")
        if verdict == "REWORK":
            # One more pass is only worth it for a REWORK (a card was cited but a
            # KEY_POINT was missing). ESCALATE means no approved card was in the
            # prompt at all, so re-running the specialist with the identical context
            # cannot change the answer - the trace showed it just doubled the prompt
            # tokens for the same ESCALATE.
            t0 = time.perf_counter()
            sp2 = model.specialist(ticket, archive_context, tr.output,
                                   trace_step="specialist-rework")
            steps.append(Step(AGENT_SPECIALIST, "llm", "specialist-rework",
                              sp2.input_tokens, sp2.output_tokens,
                              (time.perf_counter() - t0) * 1000, {"output": sp2.output}))
            cited2 = _find_card(archive_context, sp2.output.get("resolution_code"),
                                sp2.output.get("cited_ticket"))
            t0 = time.perf_counter()
            qa = model.qa(ticket, sp2.output, cited2, trace_step="qa-recheck")
            steps.append(Step(AGENT_QA, "llm", "qa-recheck", qa.input_tokens, qa.output_tokens,
                              (time.perf_counter() - t0) * 1000, {"output": qa.output}))
            sp = sp2

        answer = sp.output.get("answer", "")
        correct = is_correct(ticket, answer)
        verdict = qa.output.get("verdict")
        outcome = "solved" if verdict == "PASS" and correct else (
            "escalated" if verdict == "ESCALATE" else "failed")
        run_sp.finish(answer, outcome=outcome, resolution_code=sp.output.get("resolution_code"))
    return RunResult("baseline", ticket.id, steps, answer,
                     sp.output.get("resolution_code"), correct, outcome,
                     (time.perf_counter() - t_start) * 1000, 0.0, retrieval,
                     autonomous_correct=correct)
