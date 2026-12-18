"""Aggregate benchmark runs into the comparison table (JSON + Markdown)."""
from __future__ import annotations

from statistics import mean
from typing import Any

from .pipeline import RunResult

ARM_LABELS = {
    "first_time": "First time (day 0 — handbook only, human escalation)",
    "with_memory": "Repeat — With Memory (Meko context_search)",
    "baseline": "Baseline — no Meko, archive stuffed (8k window)",
    "baseline_full": "Baseline — no Meko, archive stuffed (32k window)",
    "baseline_4k": "Baseline — no Meko, archive stuffed (4k window, overflows)",
}

ARM_ORDER = ["first_time", "with_memory", "baseline", "baseline_full", "baseline_4k"]


def aggregate(runs: list[RunResult]) -> dict[str, Any]:
    n = len(runs)
    est_latency = [
        (r.input_tokens / 150.0 + r.output_tokens / 60.0) * 1000.0
        for r in runs
    ]
    return {
        "runs": n,
        "avg_input_tokens": round(mean(r.input_tokens for r in runs), 1),
        "avg_output_tokens": round(mean(r.output_tokens for r in runs), 1),
        "avg_total_tokens": round(mean(r.input_tokens + r.output_tokens for r in runs), 1),
        "avg_llm_calls": round(mean(r.llm_calls for r in runs), 2),
        "avg_tool_calls": round(mean(r.tool_calls for r in runs), 2),
        "avg_steps": round(mean(len(r.steps) for r in runs), 2),
        "avg_human_steps": round(mean(r.human_steps for r in runs), 2),
        "accuracy": round(mean(1.0 if r.autonomous_correct else 0.0 for r in runs), 4),
        "final_accuracy": round(mean(1.0 if r.correct else 0.0 for r in runs), 4),
        "solved_autonomously": round(mean(1.0 if r.outcome == "solved" else 0.0 for r in runs), 4),
        "escalated": round(mean(1.0 if r.outcome == "escalated" else 0.0 for r in runs), 4),
        "avg_wall_ms": round(mean(r.wall_ms for r in runs), 1),
        "avg_retrieval_ms": round(mean(r.retrieval_ms for r in runs), 1),
        "avg_est_model_ms": round(mean(est_latency), 1),
        "total_tokens": sum(r.input_tokens + r.output_tokens for r in runs),
        "total_wall_ms": round(sum(r.wall_ms for r in runs), 1),
    }


def to_markdown(payload: dict[str, Any]) -> str:
    arms = payload["arms"]
    lines: list[str] = []
    lines.append("# Repeat Never Twice — benchmark results")
    lines.append("")
    lines.append(f"Generated: {payload.get('generated_at', '')}")
    lines.append(f"Dataset: {payload['dataset']}")
    lines.append("")
    lines.append("| Arm | Runs | Avg input tok | Avg output tok | Avg total tok | Avg LLM calls | "
                 "Avg tool calls | Avg steps | Human steps | Autonomous accuracy | Final accuracy | "
                 "Solved autonomously | Avg wall ms | Avg est. model ms |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for arm in ARM_ORDER:
        if arm not in arms:
            continue
        a = arms[arm]
        lines.append(
            f"| {ARM_LABELS.get(arm, arm)} | {a['runs']} | {a['avg_input_tokens']:.0f} | "
            f"{a['avg_output_tokens']:.0f} | {a['avg_total_tokens']:.0f} | {a['avg_llm_calls']:.2f} | "
            f"{a['avg_tool_calls']:.2f} | {a['avg_steps']:.2f} | {a['avg_human_steps']:.2f} | "
            f"{a['accuracy'] * 100:.0f}% | {a['final_accuracy'] * 100:.0f}% | "
            f"{a['solved_autonomously'] * 100:.0f}% | "
            f"{a['avg_wall_ms']:.0f} | {a['avg_est_model_ms']:.0f} |")
    lines.append("")
    if "with_memory" in arms and "baseline" in arms:
        wm, bl = arms["with_memory"], arms["baseline"]
        reduction = 1.0 - wm["avg_total_tokens"] / max(1.0, bl["avg_total_tokens"])
        lines.append(f"- Token reduction (with memory vs 8k-window baseline): "
                     f"**{reduction * 100:.1f}%**")
    if "with_memory" in arms and "baseline_full" in arms:
        wm, bf = arms["with_memory"], arms["baseline_full"]
        reduction = 1.0 - wm["avg_total_tokens"] / max(1.0, bf["avg_total_tokens"])
        lines.append(f"- Token reduction (with memory vs 32k-window baseline): "
                     f"**{reduction * 100:.1f}%**")
    lines.append("")
    lines.append("Notes: tokens are counted with the repository's deterministic proxy tokenizer "
                 "(`rnt.tokens.estimate_tokens`); wall ms is measured on this machine and includes "
                 "the real Meko round-trip for the memory arm; est. model ms is "
                 "`input/150 + output/60` tokens per second for a hosted model.")
    return "\n".join(lines) + "\n"
