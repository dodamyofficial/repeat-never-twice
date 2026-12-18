"""Checks on the committed result artifacts (benchmark + web data)."""
import json
from pathlib import Path

from rnt.metrics import ARM_ORDER, aggregate, to_markdown
from rnt.pipeline import RunResult, Step

ROOT = Path(__file__).resolve().parents[1]


def test_benchmark_json_is_consistent():
    b = json.loads((ROOT / "results" / "benchmark.json").read_text(encoding="utf-8"))
    assert b["dataset"] == {"tickets": 40, "repeats": 12, "seeds": 12, "one_off": 16}
    for arm in ("first_time", "with_memory", "baseline", "baseline_full", "baseline_4k"):
        assert arm in b["arms"], arm
        assert b["arms"][arm]["runs"] == 12
    wm = b["arms"]["with_memory"]
    bl = b["arms"]["baseline"]
    assert wm["accuracy"] == 1.0
    assert wm["solved_autonomously"] == 1.0
    assert wm["avg_total_tokens"] < bl["avg_total_tokens"] * 0.25
    assert b["arms"]["first_time"]["accuracy"] == 0.0
    assert b["arms"]["first_time"]["avg_human_steps"] == 1.0
    assert b["arms"]["baseline_4k"]["accuracy"] == 0.0
    # 24 repeat-ticket runs exist for both memories arms + baselines
    arms_in_runs = {r["arm"] for r in b["runs"]}
    assert arms_in_runs == set(ARM_ORDER)


def test_markdown_report_has_all_arms():
    md = (ROOT / "results" / "benchmark.md").read_text(encoding="utf-8")
    for label in ("First time", "With Memory", "Baseline — no Meko, archive stuffed (8k window)",
                  "Baseline — no Meko, archive stuffed (32k window)",
                  "Baseline — no Meko, archive stuffed (4k window"):
        assert label in md
    assert "Token reduction" in md


def test_web_data_structure():
    data = json.loads((ROOT / "web" / "data" / "data.json").read_text(encoding="utf-8"))
    assert data["meta"]["datapack_id"] == "1a410aa9-08a2-423b-bf96-1fcf309271bb"
    tickets = data["tickets"]
    assert len(tickets) == 40
    repeats = [t for t in tickets if t["status"] == "repeat"]
    seeds = [t for t in tickets if t["status"] == "seed"]
    oneoffs = [t for t in tickets if t["status"] == "one_off"]
    assert (len(repeats), len(seeds), len(oneoffs)) == (12, 12, 16)
    for t in repeats:
        assert t["trace"] and t["trace"]["arm"] == "with_memory"
        assert t["trace"]["correct"] is True
        assert t["baseline_trace"] and t["baseline_trace"]["arm"] == "baseline"
    for t in seeds:
        assert t["trace"] and t["trace"]["arm"] == "first_time"
        assert t["trace"]["outcome"] == "escalated"
        assert t["trace"]["human_steps"] == 1
    for t in oneoffs:
        assert t["trace"] is None
    assert len(data["approval_queue"]) == 12
    assert all(a["status"] == "promoted" for a in data["approval_queue"])
    assert len(data["meko"]["memory_items"]) == 12
    assert data["meko"]["counts"]["collective_memory_count"] == 12


def test_web_assets_reference_only_local_files():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    assert 'href="styles.css"' in html
    assert 'src="app.js"' in html
    assert 'fetch("data/data.json"' in js
    # no CDN scripts / fonts: the dashboard works offline (only the repo link is external)
    assert "cdn" not in html.lower()
    assert "fonts.googleapis" not in html.lower()
    assert "<script src=\"http" not in html


def test_aggregate_and_markdown_roundtrip():
    runs = [
        RunResult("with_memory", "T-029", [
            Step("rnt-triage", "llm", "triage", 100, 20),
            Step("rnt-triage", "tool", "context_search"),
            Step("rnt-specialist", "llm", "specialist", 500, 100),
            Step("rnt-qa", "llm", "qa", 300, 30)], "ans", "CODE", True, "solved", 120.0),
        RunResult("with_memory", "T-030", [
            Step("rnt-triage", "llm", "triage", 100, 20),
            Step("rnt-specialist", "llm", "specialist", 500, 100)],
            "ans", "CODE", True, "solved", 80.0),
    ]
    agg = aggregate(runs)
    assert agg["runs"] == 2
    assert agg["avg_total_tokens"] == (1050 + 720) / 2
    assert agg["accuracy"] == 1.0
    md = to_markdown({"generated_at": "x", "dataset": {"tickets": 40},
                      "arms": {"with_memory": agg}})
    assert "With Memory" in md
