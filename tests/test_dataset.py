from rnt.dataset import (handbook_sections, load_handbook, load_root_causes,
                         load_tickets, validate_dataset)


def test_dataset_is_valid():
    tickets = load_tickets()
    causes = load_root_causes()
    assert validate_dataset(tickets, causes) == []


def test_counts_and_shape():
    tickets = load_tickets()
    causes = load_root_causes()
    assert len(tickets) == 40
    assert len(causes) == 28
    seeds = [t for t in tickets if not t.is_repeat and causes[t.root_cause].recurring]
    repeats = [t for t in tickets if t.is_repeat]
    one_off = [t for t in tickets if not causes[t.root_cause].recurring]
    assert len(seeds) == 12
    assert len(repeats) == 12
    assert len(one_off) == 16
    # every repeat points back to an earlier ticket with the same root cause
    by_id = {t.id: t for t in tickets}
    for r in repeats:
        seed = by_id[r.first_seen]
        assert seed.root_cause == r.root_cause
        assert seed.created_at < r.created_at
        assert r.root_cause == seed.root_cause


def test_handbook_covers_every_policy_ref():
    sections = handbook_sections(load_handbook())
    assert "KB-SHIP-02" in sections
    for rc in load_root_causes().values():
        for ref in rc.policy_refs:
            assert ref in sections, f"{rc.id} -> {ref}"
    # cross-language design: handbook is English, tickets are Korean
    assert "Shipping" in load_handbook()


def test_every_root_cause_has_required_metadata():
    for rc in load_root_causes().values():
        assert rc.resolution_code
        assert rc.keywords and rc.check_terms and rc.required_actions
        if rc.recurring:
            assert rc.approved_answer_template
            for term in rc.check_terms:
                assert term in rc.approved_answer_template
