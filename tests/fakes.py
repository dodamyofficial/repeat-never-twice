"""Test doubles: an in-memory Meko that mimics context_search over the 12 cards."""
from __future__ import annotations

import json
from typing import Any

from rnt.cards import format_card, parse_cards
from rnt.dataset import RootCause, Ticket


class FakeMeko:
    """Implements the small slice of MekoClient the pipeline uses."""

    def __init__(self, cards_by_ticket: dict[str, str] | None = None,
                 kb_chunks: list[str] | None = None):
        self.calls: list[tuple[str, dict]] = []
        self.stats = {"live": 0, "cached": 0, "errors": 0}
        self.cards = cards_by_ticket or {}
        self.kb_chunks = kb_chunks or []

    def call_tool(self, tool: str, arguments: dict[str, Any], **kwargs) -> str:
        self.calls.append((tool, arguments))
        return json.dumps({"ok": True})

    def call_json(self, tool: str, arguments: dict[str, Any], **kwargs) -> dict[str, Any]:
        self.calls.append((tool, arguments))
        self.stats["live"] += 1
        if tool != "context_search":
            return {"ok": True}
        return self._context_search(arguments.get("query", ""))

    def _context_search(self, query: str) -> dict[str, Any]:
        q_terms = set(query.replace("\n", " ").split())
        scored = []
        for tid, text in self.cards.items():
            card = parse_cards(text)[0]
            issue_terms = set((card.issue_text + " " + card.search_hints).split())
            overlap = len(q_terms & issue_terms) / max(1, len(q_terms | issue_terms))
            dist = round(0.25 + (1 - overlap) * 0.5, 3)
            scored.append((dist, tid, text))
        # mimic Meko's hybrid ordering: NOT sorted by distance
        scored.sort(key=lambda x: x[1])
        hits = [{"chunk_text": text, "distance": dist, "match_type": "semantic",
                 "document_id": tid} for dist, tid, text in scored]
        return {
            "results": {"knowledge_base": hits, "memory": [],
                        "conversation": {"hits": [], "thread": []}},
            "token_savings": {"total_tokens": 10000},
            "match_quality": "mid",
        }


def cards_for_seeds(tickets: list[Ticket], causes: dict[str, RootCause]) -> dict[str, str]:
    out = {}
    for t in tickets:
        if not t.is_repeat and causes[t.root_cause].recurring:
            out[t.id] = format_card(t, causes[t.root_cause], "human_support_lead")
    return out
