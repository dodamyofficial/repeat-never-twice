"""Build ``web/data/data.json`` for the static dashboard from results + state."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import (DATAPACK_ID, PENDING_FILE, RESULTS_DIR, STATE_FILE,
                     WEB_DATA)
from .dataset import load_root_causes, load_tickets


def build_web_data(state: dict[str, Any] | None = None,
                   benchmark: dict[str, Any] | None = None,
                   queue: list[dict[str, Any]] | None = None,
                   out_path: Path | str = WEB_DATA) -> dict[str, Any]:
    state = state or json.loads(Path(STATE_FILE).read_text(encoding="utf-8"))
    if benchmark is None:
        benchmark = json.loads((Path(RESULTS_DIR) / "benchmark.json").read_text(encoding="utf-8"))
    if queue is None:
        queue = json.loads(Path(PENDING_FILE).read_text(encoding="utf-8")).get("items", [])

    tickets = load_tickets()
    causes = load_root_causes()
    runs_by_arm: dict[str, dict[str, dict]] = {}
    for run in benchmark["runs"]:
        runs_by_arm.setdefault(run["arm"], {})[run["ticket_id"]] = run

    out_tickets: list[dict[str, Any]] = []
    for t in tickets:
        rc = causes[t.root_cause]
        if t.is_repeat:
            status = "repeat"
        elif rc.recurring:
            status = "seed"
        else:
            status = "one_off"
        item: dict[str, Any] = {
            "id": t.id, "created_at": t.created_at, "channel": t.channel,
            "customer": t.customer, "title": t.title, "body": t.body,
            "order": t.order, "amount": t.amount,
            "category": t.category, "root_cause": t.root_cause,
            "root_cause_name": rc.name, "is_repeat": t.is_repeat,
            "first_seen": t.first_seen, "status": status,
            "resolution_code": rc.resolution_code, "policy_refs": rc.policy_refs,
            "required_actions": rc.required_actions, "check_terms": rc.check_terms,
            "gold_answer": t.gold.get("answer_ko"),
            "trace": None, "baseline_trace": None,
        }
        if status == "repeat":
            item["trace"] = runs_by_arm.get("with_memory", {}).get(t.id)
            item["baseline_trace"] = runs_by_arm.get("baseline", {}).get(t.id)
            item["baseline_4k_trace"] = runs_by_arm.get("baseline_4k", {}).get(t.id)
        elif status == "seed":
            item["trace"] = runs_by_arm.get("first_time", {}).get(t.id)
        out_tickets.append(item)

    ids = sorted({i["id"] for i in queue})
    approval_items = []
    for item in queue:
        ticket = next((t for t in tickets if t.id == item["ticket_id"]), None)
        approval_items.append({
            "id": item["id"], "ticket_id": item["ticket_id"],
            "resolution_code": item["resolution_code"], "status": item["status"],
            "approved_by": item.get("approved_by"), "approved_at": item.get("approved_at"),
            "promoted_at": item.get("promoted_at"), "memory_id": item.get("memory_id"),
            "title": ticket.title if ticket else "",
        })

    memory_items = [
        {"ticket_id": tid, "memory_id": m.get("memory_id"),
         "resolution_code": m.get("resolution_code"), "root_cause": m.get("root_cause"),
         "promoted_at": m.get("promoted_at")}
        for tid, m in sorted(state.get("memories", {}).items())
    ]

    counts = state.get("meko_counts") or {
        "collective_memory_count": len(memory_items),
        "knowledge_base_file_count": len(state.get("kb_docs", {})),
    }

    data = {
        "meta": {
            "title": "Repeat Never Twice",
            "subtitle": "A three-agent support team that shares one governed Meko memory",
            "theme": "ContextCon · Theme 02 — Never Solve It Twice",
            "generated_at": benchmark.get("generated_at"),
            "datapack_id": DATAPACK_ID,
            "day0_datapack_id": benchmark.get("day0_datapack_id"),
            "version": "1.0.0",
        },
        "dataset": benchmark["dataset"],
        "benchmark": {"arms": benchmark["arms"], "runs": len(benchmark["runs"])},
        "meko": {
            "datapack_id": DATAPACK_ID,
            "datapack_name": "contextcon-support-memory",
            "counts": counts,
            "memory_items": memory_items,
            "kb_docs": sorted(state.get("kb_docs", {}).keys()),
            "conversations": state.get("benchmark_conversations", {}),
            "artifacts": sorted((state.get("artifacts") or {}).keys()),
            "tools_used": ["context_search", "memory_add", "memory_promote",
                           "knowledgebase_upload_document", "knowledgebase_search",
                           "knowledgebase_document_status", "conversation_create",
                           "conversation_add_message", "track_token_usage",
                           "artifact_put", "datapack_describe"],
        },
        "tickets": out_tickets,
        "approval_queue": approval_items,
    }
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data
