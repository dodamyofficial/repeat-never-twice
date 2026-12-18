from rnt.cards import parse_cards
from rnt.dataset import load_root_causes, load_tickets
from rnt.models import DeterministicModel
from rnt.pipeline import (build_archive_context, context_from_search, is_correct,
                          run_baseline, run_first_time, run_with_memory)

from fakes import FakeMeko, cards_for_seeds


def _setup():
    tickets = load_tickets()
    causes = load_root_causes()
    return tickets, causes, DeterministicModel(causes)


def test_triage_classifies_all_40():
    tickets, _, model = _setup()
    wrong = [t.id for t in tickets if model.triage(t).output["root_cause"] != t.root_cause]
    assert wrong == []


def test_specialist_matches_only_the_right_root_cause():
    tickets, causes, model = _setup()
    cards = cards_for_seeds(tickets, causes)
    context = "\n\n".join(cards.values())
    repeats = [t for t in tickets if t.is_repeat]
    assert len(repeats) == 12
    for t in repeats:
        tr = model.triage(t)
        res = model.specialist(t, context, tr.output)
        assert res.output["resolution_code"] == t.gold["resolution_code"], t.id
        assert is_correct(t, res.output["answer"])
        qa = model.qa(t, res.output, next(c for c in parse_cards(context)
                                          if c.ticket_id == res.output["cited_ticket"]))
        assert qa.output["verdict"] == "PASS"


def test_specialist_without_card_escalates():
    tickets, _, model = _setup()
    t = tickets[28]  # T-029
    tr = model.triage(t)
    res = model.specialist(t, "", tr.output)
    assert res.output["resolution_code"] is None
    qa = model.qa(t, res.output, None)
    assert qa.output["verdict"] == "ESCALATE"
    assert not is_correct(t, res.output["answer"])


def test_with_memory_arm_solves_repeat_with_fake_meko():
    tickets, causes, model = _setup()
    by_id = {t.id: t for t in tickets}
    meko = FakeMeko(cards_for_seeds(tickets, causes))
    r = run_with_memory(by_id["T-029"], model, meko, "conv-1")
    assert r.outcome == "solved" and r.correct
    assert r.llm_calls == 3 and r.tool_calls == 1 and r.human_steps == 0
    assert len(r.steps) == 4
    assert any(tool == "context_search" for tool, _ in meko.calls)
    # the context_search hits were re-sorted by distance -> closest is the RC-01 card
    assert r.resolution_code == "SHIP-STALL-RESHIP"
    assert r.input_tokens > 0 and r.output_tokens > 0


def test_first_time_arm_escalates_to_human():
    tickets, causes, model = _setup()
    seeds = [t for t in tickets if not t.is_repeat and causes[t.root_cause].recurring]
    meko = FakeMeko({})  # day 0: nothing to retrieve
    r = run_first_time(seeds[0], model, meko, "conv-ft", datapack_id="day0")
    assert r.outcome == "escalated"
    assert r.autonomous_correct is False
    assert r.correct is True  # the human approved the gold answer
    assert r.human_steps == 1
    assert len(r.steps) == 5


def test_baseline_uses_archive_and_is_expensive():
    tickets, causes, model = _setup()
    cards = cards_for_seeds(tickets, causes)
    handbook = "POLICY " * 50
    t29 = tickets[28]
    archive = [x for x in tickets if x.created_at < t29.created_at and x.id != t29.id]
    r = run_baseline(t29, model, archive, cards, handbook, context_window=32000)
    assert r.correct and r.outcome == "solved"
    assert r.input_tokens > 5000  # the whole archive sits in two prompts

    # a window too small for the archive drops the older seed cards -> escalation
    r_small = run_baseline(t29, model, archive, cards, handbook, context_window=400)
    assert r_small.input_tokens < r.input_tokens
    assert r_small.outcome in ("escalated", "failed")
    assert r_small.correct is False
    # ESCALATE (no card in the prompt) is not retried with the identical context
    assert r_small.llm_calls == 3


def test_context_search_keeps_best_hit_and_near_ties_only():
    resp = {"match_quality": "mid", "token_savings": {"total_tokens": 100},
            "results": {"knowledge_base": [
                {"chunk_text": "CHUNK_ALPHA", "distance": 0.9},
                {"chunk_text": "CHUNK_BRAVO", "distance": 0.2},
                {"chunk_text": "CHUNK_CHARLIE", "distance": 0.5},
                {"chunk_text": "CHUNK_DELTA", "distance": 0.1},
                {"chunk_text": "CHUNK_ECHO", "distance": 0.105}],
                "memory": [], "conversation": {"hits": []}}}
    ctx, summary = context_from_search(resp)
    # the best hit plus a near-tie (<= 1.10x the best distance) only
    assert ctx.index("CHUNK_DELTA") < ctx.index("CHUNK_ECHO")
    assert "CHUNK_BRAVO" not in ctx and "CHUNK_CHARLIE" not in ctx and "CHUNK_ALPHA" not in ctx
    assert summary["knowledge_base_hits"] == 5
    assert summary["knowledge_base_kept"] == 2
    assert summary["top_distance"] == 0.1
    assert summary["token_savings"] == 100


def test_context_search_caps_kept_hits_at_three():
    hits = [{"chunk_text": f"NEAR_{i}", "distance": 0.20 + i * 0.001} for i in range(6)]
    ctx, summary = context_from_search(
        {"results": {"knowledge_base": hits, "memory": [], "conversation": {"hits": []}}})
    assert summary["knowledge_base_kept"] == 3
    assert "NEAR_3" not in ctx and "NEAR_0" in ctx


def test_archive_context_respects_budget():
    tickets, causes, model = _setup()
    cards = cards_for_seeds(tickets, causes)
    archive = tickets[:28]
    ctx, info = build_archive_context(archive, "HANDBOOK", cards, 1500)
    assert info["used_tokens"] <= 1500
    assert info["included_tickets"] + info["dropped_tickets"] == len(archive)
    assert info["dropped_tickets"] > 0
