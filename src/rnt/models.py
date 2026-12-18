"""Deterministic scripted models for the triage / specialist / QA agents.

Why scripted? The benchmark must be reproducible for free: no paid LLM quota is
spent and every number in ``results/benchmark.json`` can be re-computed from the
repository. Each agent receives the same kind of prompt an LLM would receive
(system instruction + context + ticket) and the proxy tokenizer counts the exact
prompt and completion text. The only thing that differs between the arms is the
**context** the agent gets from Meko.

The specialist reuses a resolution card only when its context actually contains
a matching card (TF-IDF overlap + triage root-cause bonus). If no card matches it
falls back to a generic holding reply and QA escalates to a human.
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from dataclasses import dataclass, field

from . import tracing
from .cards import Card, fill_template, parse_cards
from .dataset import RootCause, Ticket

# ---------------------------------------------------------------------------
# System prompts (kept short; they are part of every measured prompt)
# ---------------------------------------------------------------------------
SYSTEM_TRIAGE = (
    "You are the TRIAGE agent of Midori Studio customer support. Classify the Korean ticket "
    "and name the most likely root cause. Return JSON: "
    '{"category": "...", "root_cause": "RC-NN", "priority": "low|normal|high"}.'
)
SYSTEM_SPECIALIST = (
    "You are the SPECIALIST agent of Midori Studio customer support. Answer the Korean ticket "
    "in Korean, using ONLY an approved resolution card from the context (or the policy handbook). "
    'Return JSON: {"resolution_code": "...|null", "answer": "...", "cited_ticket": "...|null"}.'
)
SYSTEM_QA = (
    "You are the QA agent. Check the draft against the cited resolution card and the policy: "
    "all KEY_POINTS must appear in the answer, and no fact may come from outside the card. "
    'Return JSON: {"verdict": "PASS|REWORK|ESCALATE", "reason": "..."}.'
)

HOLDING_REPLY = (
    "안녕하세요, 미도리 스튜디오입니다. 문의하신 내용을 확인했습니다. "
    "정확한 안내를 위해 주문번호와 상세 내용을 확인한 뒤 담당자가 다시 안내드리겠습니다."
)

PRIORITY_KEYWORDS = ("중복 결제", "깨져", "파손", "불량", "만료", "결제가 두 번")

TERM_RE = re.compile(r"[가-힣]{2,}|[a-z0-9]{2,}")


def terms(text: str) -> set[str]:
    return set(TERM_RE.findall(text.lower()))


@dataclass
class ModelResult:
    """One model call: the prompt that went in and the completion that came out."""

    prompt: str
    completion: str
    output: dict = field(default_factory=dict)

    @property
    def input_tokens(self) -> int:
        from .tokens import estimate_tokens
        return estimate_tokens(self.prompt)

    @property
    def output_tokens(self) -> int:
        from .tokens import estimate_tokens
        return estimate_tokens(self.completion)


class DeterministicModel:
    """Keyword classifier + TF-IDF card matcher standing in for the LLM."""

    #: Minimum TF-IDF overlap for a card to count as a match (calibrated on the 12 seeds).
    MATCH_THRESHOLD = 0.16

    def __init__(self, root_causes: dict[str, RootCause]):
        self.root_causes = root_causes

    # -- triage --------------------------------------------------------------
    def triage(self, ticket: Ticket, context_block: str = "", *,
               trace_step: str = "triage") -> ModelResult:
        prompt = build_triage_prompt(ticket, context_block)
        with tracing.chat_span("triage", trace_step, prompt,
                               system_instructions=SYSTEM_TRIAGE) as sp:
            text = ticket.text.lower()
            scores = {
                rc.id: sum(len(kw) + 1 for kw in rc.keywords if kw.lower() in text)
                for rc in self.root_causes.values()
            }
            best_rc = max(scores, key=lambda rid: (scores[rid], -int(rid.split("-")[1])))
            if scores[best_rc] == 0:
                best_rc = ""
            priority = "high" if any(k in ticket.text for k in PRIORITY_KEYWORDS) else "normal"
            out = {
                "category": self.root_causes[best_rc].category if best_rc else "other",
                "root_cause": best_rc or None,
                "priority": priority,
            }
            completion = json.dumps(out, ensure_ascii=False)
            sp.finish(completion, output=out)
        return ModelResult(prompt, completion, out)

    # -- specialist ----------------------------------------------------------
    def specialist(self, ticket: Ticket, context_block: str, triage_output: dict, *,
                   trace_step: str = "specialist") -> ModelResult:
        prompt = build_specialist_prompt(ticket, context_block, triage_output)
        with tracing.chat_span("specialist", trace_step, prompt,
                               system_instructions=SYSTEM_SPECIALIST) as sp:
            cards = parse_cards(context_block)
            card, score = self._best_card(ticket, cards, triage_output.get("root_cause"))
            if card is not None and score >= self.MATCH_THRESHOLD:
                answer = fill_template(card.answer_template, ticket)
                out = {
                    "resolution_code": card.resolution_code,
                    "answer": answer,
                    "cited_ticket": card.ticket_id,
                    "match_score": round(score, 4),
                }
            else:
                out = {"resolution_code": None, "answer": HOLDING_REPLY, "cited_ticket": None,
                       "match_score": round(score, 4)}
            completion = json.dumps(out, ensure_ascii=False)
            sp.finish(completion, output=out)
        return ModelResult(prompt, completion, out)

    def _best_card(self, ticket: Ticket, cards: list[Card],
                   triage_root_cause: str | None) -> tuple[Card | None, float]:
        if not cards:
            return None, 0.0
        doc_terms = [terms(c.raw) for c in cards]
        df = Counter()
        for ts in doc_terms:
            df.update(ts)
        n = len(cards)
        t_terms = terms(ticket.text)
        # Candidates: cards for the root cause the triage agent named; if triage
        # named none, every card is a candidate (pure text match).
        candidate_ids = {c.ticket_id for c in cards
                         if triage_root_cause and c.root_cause == triage_root_cause}
        best: tuple[float, Card] = (0.0, cards[0])
        for card, c_terms in zip(cards, doc_terms):
            if candidate_ids and card.ticket_id not in candidate_ids:
                continue
            shared = t_terms & c_terms
            if not shared:
                base = 0.0
            else:
                idf_sum = sum(math.log(1.0 + n / (1.0 + df[t])) for t in shared)
                base = idf_sum / math.sqrt(max(1, len(t_terms)) * max(1, len(c_terms))) * 4.0
            score = base + (0.05 if triage_root_cause and card.root_cause == triage_root_cause else 0.0)
            if score > best[0]:
                best = (score, card)
        return best[1], best[0]

    # -- QA ------------------------------------------------------------------
    def qa(self, ticket: Ticket, draft: dict, cited_card: Card | None, *,
           trace_step: str = "qa") -> ModelResult:
        prompt = build_qa_prompt(ticket, draft, cited_card)
        with tracing.chat_span("qa", trace_step, prompt,
                               system_instructions=SYSTEM_QA) as sp:
            if not draft.get("resolution_code"):
                out = {"verdict": "ESCALATE",
                       "reason": "no approved resolution card matched; policy reference only"}
            elif cited_card is None:
                out = {"verdict": "REWORK", "reason": "cited resolution card is not in context"}
            else:
                missing = [kp for kp in cited_card.key_points if kp not in draft.get("answer", "")]
                if missing:
                    out = {"verdict": "REWORK", "reason": f"KEY_POINTS missing: {', '.join(missing)}"}
                else:
                    out = {"verdict": "PASS",
                           "reason": f"reused {cited_card.resolution_code} from {cited_card.ticket_id}"}
            completion = json.dumps(out, ensure_ascii=False)
            sp.finish(completion, output=out)
        return ModelResult(prompt, completion, out)


# ---------------------------------------------------------------------------
# Prompt builders
# ---------------------------------------------------------------------------
def ticket_block(ticket: Ticket) -> str:
    return (
        f"[TICKET {ticket.id}] channel={ticket.channel} received={ticket.created_at}\n"
        f"제목: {ticket.title}\n본문: {ticket.body}"
    )


def build_triage_prompt(ticket: Ticket, context_block: str = "") -> str:
    parts = [SYSTEM_TRIAGE]
    if context_block:
        parts.append("[CONTEXT]\n" + context_block)
    parts.append(ticket_block(ticket))
    parts.append("[TRIAGE REQUEST] Return JSON.")
    return "\n\n".join(parts)


def build_specialist_prompt(ticket: Ticket, context_block: str, triage_output: dict) -> str:
    parts = [SYSTEM_SPECIALIST]
    if context_block:
        parts.append("[CONTEXT]\n" + context_block)
    parts.append(ticket_block(ticket))
    parts.append("[TRIAGE]\n" + json.dumps(triage_output, ensure_ascii=False))
    parts.append("[SPECIALIST REQUEST] Write the Korean customer reply as JSON.")
    return "\n\n".join(parts)


def build_qa_prompt(ticket: Ticket, draft: dict, cited_card: Card | None) -> str:
    parts = [SYSTEM_QA, ticket_block(ticket)]
    parts.append("[DRAFT]\n" + json.dumps(draft, ensure_ascii=False))
    if cited_card is not None:
        parts.append("[CITED CARD]\n" + cited_card.raw)
    parts.append("[QA REQUEST] Return JSON.")
    return "\n\n".join(parts)
