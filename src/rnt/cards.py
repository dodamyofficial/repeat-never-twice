"""Resolution cards: the text format shared by Meko memories and past-ticket archives.

A card is a short block of text that carries everything a specialist agent needs
to reuse an approved fix:

    [RESOLUTION CARD]
    RESOLUTION_CODE: SHIP-STALL-RESHIP
    ROOT_CAUSE: RC-01
    ROOT_CAUSE_NAME: ...
    POLICY: KB-SHIP-02
    KEY_POINTS: 재발송 | 새 송장 | 추가 비용
    TICKET: T-001
    APPROVED_BY: human_support_lead
    ISSUE_TEXT: <the original Korean customer issue>
    SEARCH_HINTS: 배송, 송장, 집하
    ANSWER_TEMPLATE: 안녕하세요, ... {order} ...
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .dataset import RootCause, Ticket

CARD_HEADER = "[RESOLUTION CARD]"
_FIELD_NAMES = ("RESOLUTION_CODE", "ROOT_CAUSE_NAME", "ROOT_CAUSE", "POLICY", "KEY_POINTS",
                "TICKET", "APPROVED_BY", "ISSUE_TEXT", "SEARCH_HINTS", "ANSWER_TEMPLATE")
_FIELD_RE = re.compile(r"^([A-Z_]+):\s?(.*)$")
# Knowledge-base chunks flatten newlines into spaces, so put the field boundaries back.
_FLATTENED_RE = re.compile(r"\s+(?=(?:" + "|".join(_FIELD_NAMES) + r"):\s?)")
_SIZE_RE = re.compile(r"(?<![A-Za-z])(XXL|XL|XS|S|M|L)(?![A-Za-z])")
_BILLING_RE = re.compile(r"(\d{1,2}\s*월\s*\d{1,2}\s*일)")


@dataclass
class Card:
    resolution_code: str
    root_cause: str
    root_cause_name: str
    policy: str
    key_points: list[str]
    ticket_id: str
    approved_by: str
    issue_text: str
    search_hints: str
    answer_template: str
    raw: str = ""
    extras: dict[str, str] = field(default_factory=dict)


def format_card(ticket: Ticket, rc: RootCause, approved_by: str) -> str:
    """Render the approved resolution for ``ticket`` as a card."""
    template = rc.approved_answer_template
    if not template:
        raise ValueError(f"root cause {rc.id} has no approved answer template")
    lines = [
        CARD_HEADER,
        f"RESOLUTION_CODE: {rc.resolution_code}",
        f"ROOT_CAUSE: {rc.id}",
        f"ROOT_CAUSE_NAME: {rc.name}",
        f"POLICY: {', '.join(rc.policy_refs)}",
        f"KEY_POINTS: {' | '.join(rc.check_terms)}",
        f"TICKET: {ticket.id}",
        f"APPROVED_BY: {approved_by}",
        f"ISSUE_TEXT: {ticket.title} — {ticket.body}",
        f"SEARCH_HINTS: {', '.join(rc.keywords)}",
        f"ANSWER_TEMPLATE: {template}",
    ]
    return "\n".join(lines)


def parse_cards(text: str) -> list[Card]:
    """Find every resolution card in ``text`` (memory hits, archive dumps, KB chunks)."""
    text = _FLATTENED_RE.sub("\n", text)
    cards: list[Card] = []
    blocks = text.split(CARD_HEADER)
    for block in blocks[1:]:
        fields: dict[str, str] = {}
        for line in block.splitlines():
            m = _FIELD_RE.match(line.strip())
            if m:
                fields.setdefault(m.group(1), m.group(2).strip())
        if "RESOLUTION_CODE" not in fields:
            continue
        cards.append(Card(
            resolution_code=fields.get("RESOLUTION_CODE", ""),
            root_cause=fields.get("ROOT_CAUSE", ""),
            root_cause_name=fields.get("ROOT_CAUSE_NAME", ""),
            policy=fields.get("POLICY", ""),
            key_points=[k.strip() for k in fields.get("KEY_POINTS", "").split("|") if k.strip()],
            ticket_id=fields.get("TICKET", ""),
            approved_by=fields.get("APPROVED_BY", ""),
            issue_text=fields.get("ISSUE_TEXT", ""),
            search_hints=fields.get("SEARCH_HINTS", ""),
            answer_template=fields.get("ANSWER_TEMPLATE", ""),
            raw=CARD_HEADER + block.rstrip(),
        ))
    return cards


def detect_size(text: str) -> str:
    m = _SIZE_RE.search(text)
    return m.group(1) if m else ""


def detect_billing_date(text: str) -> str:
    m = _BILLING_RE.search(text)
    return re.sub(r"\s+", " ", m.group(1)).strip() if m else ""


def fill_template(template: str, ticket: Ticket) -> str:
    """Fill the placeholders of an approved answer template for this ticket."""
    amount = ""
    try:
        amount = f"{int(ticket.amount):,}"
    except (TypeError, ValueError):
        pass
    values = {
        "order": ticket.order or "[주문번호]",
        "amount": amount or "[금액]",
        "size": detect_size(ticket.text) or "[사이즈]",
        "billing": detect_billing_date(ticket.text) or "[결제일]",
        "deadline": detect_billing_date(ticket.text) or "[해지 기한]",
    }
    try:
        return template.format(**values)
    except (KeyError, IndexError, ValueError):
        # Unknown placeholder -> leave the template as-is (still readable).
        return template
