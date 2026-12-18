"""Seed the Meko datapack: knowledge base, approved resolutions, collective memory.

Flow (all synthetic data):

1. ``ensure_conversation``  – one build conversation that nests every trace.
2. ``upload_handbook``      – the English policy handbook goes to the knowledge base.
3. ``seed_approved_resolutions`` – for each of the 12 recurring root causes:
      propose -> human approve -> ``memory_add`` -> ``memory_promote`` (Collective
      Memory) **and** file the approved card as a Korean knowledge-base document.

Why the extra KB document? On Meko Cloud a promoted memory is indexed only for
keyword search — its vector comes back at distance ~1.0 for every query, so
``context_search`` never returns it (yugabyte/meko issue #548). The workaround
in that issue is exactly this: file the approved learning as a KB document too.
The card is in Korean so Korean tickets match it semantically.
"""
from __future__ import annotations

import base64
import hashlib
import json
import time
from pathlib import Path
from typing import Any

import requests

from .approval import approve, mark_promoted, propose
from .cards import format_card
from .config import (AGENT_SPECIALIST, DATAPACK_ID, HUMAN_APPROVER, KB_DIR,
                     KB_FILENAME, PENDING_FILE, STATE_FILE)
from .dataset import RootCause, Ticket
from .meko import MekoClient
from .state import load_state, now_kst, save_state


def _ensure_state(state: dict[str, Any]) -> dict[str, Any]:
    state.setdefault("datapack_id", DATAPACK_ID)
    state.setdefault("memories", {})
    state.setdefault("kb_docs", {})
    return state


def ensure_conversation(client: MekoClient, state: dict[str, Any]) -> str:
    if state.get("conversation_id"):
        return state["conversation_id"]
    resp = client.call_json("conversation_create", {
        "datapack_id": DATAPACK_ID, "agent_id": "rnt-build",
        "title": "Repeat Never Twice — build session",
        "metadata": json.dumps({"purpose": "contextcon hackathon build"}),
    })
    state["conversation_id"] = resp["id"]
    save_state(state)
    return resp["id"]


def _upload_file(client: MekoClient, conversation_id: str, filename: str, data: bytes,
                 content_type: str = "text/markdown",
                 datapack_id: str | None = None) -> dict[str, Any]:
    """Ask for a presigned URL, POST the bytes, poll until indexed."""
    dp = datapack_id or DATAPACK_ID
    resp = client.call_json("knowledgebase_upload_document", {
        "filename": filename, "size": len(data),
        "content_hash": hashlib.sha256(data).hexdigest(),
        "content_head_base64": base64.b64encode(data[:3072]).decode(),
        "conversation_id": conversation_id, "datapack_id": dp,
        "agent_id": AGENT_SPECIALIST,
    })
    key = resp.get("key", "")
    if resp.get("already_uploaded"):
        return {"key": key, "status": "already_uploaded"}
    put = requests.post(resp["url"], data=list(resp["fields"].items()),
                        files={"file": (filename, data, content_type)}, timeout=120)
    if put.status_code not in (200, 201, 204):
        raise RuntimeError(f"S3 upload failed: {put.status_code} {put.text[:200]}")
    for _ in range(20):
        st = client.call_json("knowledgebase_document_status", {
            "document_key": key, "conversation_id": conversation_id, "datapack_id": dp})
        status = (st.get("state") or st.get("document_status") or "").lower()
        if status in ("completed", "indexed", "ready"):
            return {"key": key, "status": "completed"}
        if status in ("failed", "error"):
            raise RuntimeError(f"indexing failed: {json.dumps(st)[:300]}")
        time.sleep(3)
    return {"key": key, "status": "pending"}


def upload_handbook(client: MekoClient, state: dict[str, Any]) -> dict[str, Any]:
    state = _ensure_state(state)
    cid = ensure_conversation(client, state)
    if state.get("kb_docs", {}).get(KB_FILENAME, {}).get("status") == "completed":
        return state["kb_docs"][KB_FILENAME]
    data = (KB_DIR / KB_FILENAME).read_bytes()
    res = _upload_file(client, cid, KB_FILENAME, data)
    res["uploaded_at"] = now_kst()
    state.setdefault("kb_docs", {})[KB_FILENAME] = res
    save_state(state)
    return res


def resolution_doc_name(ticket: Ticket, rc: RootCause) -> str:
    return f"resolution_{ticket.id}_{rc.id}.md"


def seed_approved_resolutions(client: MekoClient, state: dict[str, Any],
                              tickets: list[Ticket], causes: dict[str, RootCause],
                              queue_path: Path | str = PENDING_FILE) -> dict[str, Any]:
    """Approve the 12 recurring fixes through the gate, store + promote + file them."""
    state = _ensure_state(state)
    cid = ensure_conversation(client, state)

    seeds = [t for t in tickets
             if not t.is_repeat and causes[t.root_cause].recurring]
    # ---- 1. approval gate: propose, then a human approves ---------------------
    for t in seeds:
        rc = causes[t.root_cause]
        card = format_card(t, rc, HUMAN_APPROVER)
        item = propose(t.id, rc.resolution_code, card, queue_path)
        if item["status"] == "pending":
            approve(item["id"], HUMAN_APPROVER, queue_path)

    # ---- 2. memory_add (private) for every approved seed ---------------------
    for t in seeds:
        rc = causes[t.root_cause]
        if t.id in state["memories"] and state["memories"][t.id].get("memory_id"):
            continue
        card = format_card(t, rc, HUMAN_APPROVER)
        resp = client.call_json("memory_add", {
            "text": card, "conversation_id": cid, "agent_id": AGENT_SPECIALIST,
            "datapack_id": DATAPACK_ID,
            "metadata": json.dumps({"ticket_id": t.id, "resolution_code": rc.resolution_code,
                                    "root_cause": rc.id, "approved_by": HUMAN_APPROVER,
                                    "source": "approval_gate"}),
        })
        memory_id = resp["results"][0]["id"]
        state["memories"][t.id] = {
            "memory_id": memory_id, "resolution_code": rc.resolution_code,
            "root_cause": rc.id, "added_at": now_kst(),
        }
        save_state(state)

    # ---- 3. memory_promote -> Collective Memory ------------------------------
    to_promote = [m["memory_id"] for t, m in state["memories"].items()
                  if m.get("memory_id") and not m.get("promoted_at")]
    if to_promote:
        resp = client.call_json("memory_promote", {
            "memory_ids": to_promote, "conversation_id": cid,
            "agent_id": AGENT_SPECIALIST, "datapack_id": DATAPACK_ID})
        inserted = set(resp.get("inserted_ids", []))
        for t_id, m in state["memories"].items():
            if m.get("memory_id") in inserted:
                m["promoted_at"] = now_kst()
        save_state(state)

    # ---- 4. file each approved card as a Korean KB document ------------------
    for t in seeds:
        rc = causes[t.root_cause]
        fn = resolution_doc_name(t, rc)
        doc = state["kb_docs"].get(fn)
        if doc and doc.get("status") in ("completed", "already_uploaded"):
            continue
        card = format_card(t, rc, HUMAN_APPROVER).encode("utf-8")
        res = _upload_file(client, cid, fn, card)
        res["uploaded_at"] = now_kst()
        res["ticket_id"] = t.id
        res["resolution_code"] = rc.resolution_code
        state["kb_docs"][fn] = res
        save_state(state)

    # ---- 5. mark queue items promoted ---------------------------------------
    from .state import load_queue, save_queue
    items = load_queue(queue_path)
    ids_by_ticket = {t_id: m.get("memory_id") for t_id, m in state["memories"].items()}
    for item in items:
        if item["status"] == "approved" and item["ticket_id"] in ids_by_ticket:
            item["memory_id"] = ids_by_ticket[item["ticket_id"]]
            item["status"] = "promoted"
            item["promoted_at"] = item.get("promoted_at") or now_kst()
    save_queue(items, queue_path)
    return state


def init_state_with_known_values() -> dict[str, Any]:
    state = load_state()
    state.setdefault("datapack_id", DATAPACK_ID)
    state.setdefault("conversation_id", "da63171a7c644b278fd5884558f06aae")
    state.setdefault("memories", {})
    state.setdefault("kb_docs", {})
    state["memories"].setdefault("T-001", {
        "memory_id": "9cbb653d-a231-4f3b-912e-2275742ceca7",
        "resolution_code": "SHIP-STALL-RESHIP", "root_cause": "RC-01",
        "promoted_at": "2026-12-18T03:50:02+00:00",
    })
    save_state(state)
    return state


def ensure_benchmark_conversation(client: MekoClient, state: dict[str, Any],
                                  arm: str) -> str:
    """One stored conversation per benchmark arm, for Langfuse trace nesting."""
    state = _ensure_state(state)
    convs = state.setdefault("benchmark_conversations", {})
    if convs.get(arm):
        return convs[arm]
    title = {
        "with_memory": "Repeat Never Twice — benchmark: WITH MEMORY (Meko context_search)",
        "first_time": "Repeat Never Twice — benchmark: FIRST TIME (day-0, handbook only)",
        "baseline": "Repeat Never Twice — benchmark: BASELINE (no Meko, archive in prompt)",
    }.get(arm, f"Repeat Never Twice — benchmark: {arm}")
    resp = client.call_json("conversation_create", {
        "datapack_id": DATAPACK_ID, "agent_id": "rnt-orchestrator",
        "title": title, "metadata": json.dumps({"arm": arm, "purpose": "benchmark"}),
    })
    convs[arm] = resp["id"]
    save_state(state)
    return resp["id"]


def create_day0_datapack(client: MekoClient, state: dict[str, Any]) -> str:
    """A snapshot datapack that holds the handbook ONLY — the 'day 0' world.

    The first-time arm is measured there: no approved resolution exists yet, so
    the agent has nothing to reuse and must escalate to a human.
    """
    state = _ensure_state(state)
    if state.get("day0_datapack_id"):
        return state["day0_datapack_id"]
    resp = client.call_json("datapack_create", {
        "name": "contextcon-day0-first-time",
        "conversation_id": state["conversation_id"],
        "description": "Day-0 snapshot for the first-time arm: English policy handbook only, no approved resolutions.",
    })
    dp = resp.get("datapack_id") or resp.get("id")
    if not dp:
        raise RuntimeError(f"datapack_create gave no id: {json.dumps(resp)[:300]}")
    state["day0_datapack_id"] = dp
    save_state(state)

    data = (KB_DIR / KB_FILENAME).read_bytes()
    res = _upload_file(client, state["conversation_id"], KB_FILENAME, data, datapack_id=dp)
    res["uploaded_at"] = now_kst()
    state["day0_kb_docs"] = {KB_FILENAME: res}
    save_state(state)
    return dp
