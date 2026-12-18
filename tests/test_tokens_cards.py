from rnt.cards import (CARD_HEADER, detect_billing_date, detect_size,
                       fill_template, format_card, parse_cards)
from rnt.dataset import load_root_causes, load_tickets
from rnt.tokens import estimate_messages_tokens, estimate_tokens


def test_tokens_monotonic_and_positive():
    assert estimate_tokens("") == 0
    a = estimate_tokens("배송이 안 와요")
    b = estimate_tokens("배송이 안 와요. 송장도 그대로예요. 확인 부탁드립니다.")
    assert 0 < a < b
    assert estimate_tokens("hello world") >= 2
    assert estimate_messages_tokens(["a", "b"]) == estimate_tokens("a") + estimate_tokens("b") + 8


def test_card_roundtrip():
    tickets = load_tickets()
    causes = load_root_causes()
    seed = tickets[0]  # T-001
    card_text = format_card(seed, causes[seed.root_cause], "human_support_lead")
    assert card_text.startswith(CARD_HEADER)
    cards = parse_cards(card_text)
    assert len(cards) == 1
    c = cards[0]
    assert c.resolution_code == "SHIP-STALL-RESHIP"
    assert c.root_cause == "RC-01"
    assert c.ticket_id == "T-001"
    assert c.key_points == ["재발송", "새 송장", "추가 비용"]


def test_parse_cards_handles_flattened_kb_chunk():
    tickets = load_tickets()
    causes = load_root_causes()
    text = format_card(tickets[0], causes[tickets[0].root_cause], "human_support_lead")
    flattened = "prefix noise " + text.replace("\n", " ") + " trailing"
    cards = parse_cards(flattened)
    assert len(cards) == 1
    assert cards[0].resolution_code == "SHIP-STALL-RESHIP"
    assert cards[0].ticket_id == "T-001"


def test_fill_template_placeholders():
    tickets = {t.id: t for t in load_tickets()}
    causes = load_root_causes()
    t = tickets["T-030"]  # repeat of RC-02, amount 32000
    out = fill_template(causes["RC-02"].approved_answer_template, t)
    assert "20261202-0955" in out
    assert "32,000" in out
    assert "{order}" not in out and "{amount}" not in out
    t40 = tickets["T-040"]
    out12 = fill_template(causes["RC-12"].approved_answer_template, t40)
    assert "12월 20일" in out12
    t34 = tickets["T-034"]
    assert detect_size(t34.text) == "S"
    assert detect_billing_date(tickets["T-012"].text) == "11월 20일"
