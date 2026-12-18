"""Small JSON state helpers (state/meko_state.json, pending approvals queue)."""
from __future__ import annotations

import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any

from .config import STATE_FILE, PENDING_FILE

KST = timezone(timedelta(hours=9))


def now_kst() -> str:
    return datetime.now(KST).isoformat(timespec="seconds")


def load_state(path: Path | str = STATE_FILE) -> dict[str, Any]:
    p = Path(path)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {}


def save_state(state: dict[str, Any], path: Path | str = STATE_FILE) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def load_queue(path: Path | str = PENDING_FILE) -> list[dict[str, Any]]:
    p = Path(path)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8")).get("items", [])
    return []


def save_queue(items: list[dict[str, Any]], path: Path | str = PENDING_FILE) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"items": items}, ensure_ascii=False, indent=2), encoding="utf-8")
