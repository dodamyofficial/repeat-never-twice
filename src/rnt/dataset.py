"""Load and validate the synthetic dataset."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import DATA_DIR, KB_DIR, KB_FILENAME


@dataclass(frozen=True)
class Ticket:
    id: str
    created_at: str
    channel: str
    customer: str
    title: str
    body: str
    order: str
    amount: str
    category: str
    root_cause: str
    is_repeat: bool
    first_seen: str | None
    gold: dict[str, Any]

    @property
    def text(self) -> str:
        return f"{self.title}\n{self.body}"

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Ticket":
        return cls(**{k: d[k] for k in (
            "id", "created_at", "channel", "customer", "title", "body", "order", "amount",
            "category", "root_cause", "is_repeat", "first_seen", "gold")})


@dataclass(frozen=True)
class RootCause:
    id: str
    name: str
    category: str
    recurring: bool
    resolution_code: str
    policy_refs: list[str]
    required_actions: list[str]
    check_terms: list[str]
    keywords: list[str]
    approved_answer_template: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "RootCause":
        return cls(**{k: d[k] for k in (
            "id", "name", "category", "recurring", "resolution_code", "policy_refs",
            "required_actions", "check_terms", "keywords")},
            approved_answer_template=d.get("approved_answer_template", ""))


def load_tickets(path: Path | None = None) -> list[Ticket]:
    p = path or (DATA_DIR / "tickets_ko.json")
    raw = json.loads(p.read_text(encoding="utf-8"))
    return [Ticket.from_dict(t) for t in raw["tickets"]]


def load_root_causes(path: Path | None = None) -> dict[str, RootCause]:
    p = path or (DATA_DIR / "root_causes.json")
    raw = json.loads(p.read_text(encoding="utf-8"))
    return {rc["id"]: RootCause.from_dict(rc) for rc in raw["root_causes"]}


def load_handbook(path: Path | None = None) -> str:
    p = path or (KB_DIR / KB_FILENAME)
    return p.read_text(encoding="utf-8")


def handbook_sections(text: str | None = None) -> dict[str, str]:
    """Split the handbook into {section_id: section_text} keyed by ``KB-XXX-NN``."""
    text = text if text is not None else load_handbook()
    sections: dict[str, str] = {}
    current: str | None = None
    buf: list[str] = []
    for line in text.splitlines():
        if line.startswith("### "):
            if current:
                sections[current] = "\n".join(buf).strip()
            head = line[4:].strip()
            current = head.split(" ")[0]
            buf = [line]
        elif current:
            buf.append(line)
    if current:
        sections[current] = "\n".join(buf).strip()
    return sections


def validate_dataset(tickets: list[Ticket], causes: dict[str, RootCause]) -> list[str]:
    """Return a list of problems (empty when the dataset is consistent)."""
    problems: list[str] = []
    if len(tickets) != 40:
        problems.append(f"expected 40 tickets, got {len(tickets)}")
    ids = [t.id for t in tickets]
    if len(ids) != len(set(ids)):
        problems.append("duplicate ticket ids")

    repeats = [t for t in tickets if t.is_repeat]
    if len(repeats) != 12:
        problems.append(f"expected 12 repeat tickets, got {len(repeats)}")

    by_id = {t.id: t for t in tickets}
    for t in tickets:
        rc = causes.get(t.root_cause)
        if rc is None:
            problems.append(f"{t.id}: unknown root cause {t.root_cause}")
            continue
        if t.gold["resolution_code"] != rc.resolution_code:
            problems.append(f"{t.id}: resolution code mismatch")
        if t.gold["check_terms"] != rc.check_terms:
            problems.append(f"{t.id}: check terms mismatch")
        for ref in rc.policy_refs:
            if ref not in handbook_sections():
                problems.append(f"{t.id}: policy ref {ref} missing from handbook")
        if t.is_repeat:
            if not t.first_seen or t.first_seen not in by_id:
                problems.append(f"{t.id}: repeat ticket without a valid first_seen")
                continue
            seed = by_id[t.first_seen]
            if seed.root_cause != t.root_cause:
                problems.append(f"{t.id}: first_seen root cause differs")
            if seed.created_at >= t.created_at:
                problems.append(f"{t.id}: repeat is not later than its first occurrence")
        else:
            if t.first_seen is not None:
                problems.append(f"{t.id}: non-repeat has first_seen set")
        if "answer_ko" in t.gold:
            missing = [term for term in t.gold["check_terms"] if term not in t.gold["answer_ko"]]
            if missing:
                problems.append(f"{t.id}: gold answer misses check terms {missing}")

    # every recurring root cause must have exactly one first occurrence + one repeat
    for rc_id, rc in causes.items():
        group = [t for t in tickets if t.root_cause == rc_id]
        if rc.recurring:
            seeds = [t for t in group if not t.is_repeat]
            reps = [t for t in group if t.is_repeat]
            if len(seeds) != 1 or len(reps) != 1:
                problems.append(f"{rc_id}: recurring root cause should have 1 seed + 1 repeat "
                                f"(got {len(seeds)} seeds, {len(reps)} repeats)")
        else:
            if len(group) != 1:
                problems.append(f"{rc_id}: one-off root cause should have exactly 1 ticket")
    return problems
