"""Human-in-the-loop approval gate.

Every resolved ticket produces a candidate fix. It waits in the approval queue
until a human support lead approves it; only an approved candidate is written to
Meko (``memory_add``) and promoted into the shared knowledge base
(``memory_promote``). A rejected candidate never reaches Meko.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import PENDING_FILE
from .state import load_queue, now_kst, save_queue


def propose(ticket_id: str, resolution_code: str, card_text: str,
            queue_path: Path | str = PENDING_FILE) -> dict[str, Any]:
    """Add a candidate fix to the approval queue (status: pending)."""
    items = load_queue(queue_path)
    for item in items:
        if item["ticket_id"] == ticket_id and item["status"] == "pending":
            return item
    next_no = 1 + max((int(i["id"].split("-")[1]) for i in items), default=0)
    item = {
        "id": f"AP-{next_no:03d}",
        "ticket_id": ticket_id,
        "resolution_code": resolution_code,
        "card_text": card_text,
        "created_at": now_kst(),
        "status": "pending",
        "approved_by": None,
        "approved_at": None,
        "memory_id": None,
        "promoted_at": None,
    }
    items.append(item)
    save_queue(items, queue_path)
    return item


def approve(pending_id: str, approver: str, queue_path: Path | str = PENDING_FILE) -> dict[str, Any]:
    items = load_queue(queue_path)
    for item in items:
        if item["id"] == pending_id:
            if item["status"] == "approved":
                return item
            if item["status"] != "pending":
                raise ValueError(f"{pending_id} is {item['status']}, not pending")
            item["status"] = "approved"
            item["approved_by"] = approver
            item["approved_at"] = now_kst()
            save_queue(items, queue_path)
            return item
    raise KeyError(f"pending item {pending_id} not found")


def reject(pending_id: str, approver: str, reason: str = "",
           queue_path: Path | str = PENDING_FILE) -> dict[str, Any]:
    items = load_queue(queue_path)
    for item in items:
        if item["id"] == pending_id:
            item["status"] = "rejected"
            item["approved_by"] = approver
            item["approved_at"] = now_kst()
            item["reject_reason"] = reason
            save_queue(items, queue_path)
            return item
    raise KeyError(f"pending item {pending_id} not found")


def mark_promoted(pending_id: str, memory_id: str,
                  queue_path: Path | str = PENDING_FILE) -> dict[str, Any]:
    items = load_queue(queue_path)
    for item in items:
        if item["id"] == pending_id:
            item["memory_id"] = memory_id
            item["status"] = "promoted"
            item["promoted_at"] = now_kst()
            save_queue(items, queue_path)
            return item
    raise KeyError(pending_id)


def pending_count(queue_path: Path | str = PENDING_FILE) -> int:
    return sum(1 for i in load_queue(queue_path) if i["status"] == "pending")


def as_json(queue_path: Path | str = PENDING_FILE) -> str:
    return json.dumps(load_queue(queue_path), ensure_ascii=False, indent=2)
