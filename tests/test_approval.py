import pytest

from rnt.approval import (approve, mark_promoted, pending_count, propose,
                          reject)


def test_propose_approve_promote_flow(tmp_path):
    q = tmp_path / "queue.json"
    item = propose("T-001", "SHIP-STALL-RESHIP", "[RESOLUTION CARD] ...", q)
    assert item["status"] == "pending"
    assert item["id"] == "AP-001"
    assert pending_count(q) == 1

    # proposing the same ticket again returns the same pending item (idempotent)
    again = propose("T-001", "SHIP-STALL-RESHIP", "[RESOLUTION CARD] ...", q)
    assert again["id"] == "AP-001"
    assert pending_count(q) == 1

    approved = approve("AP-001", "human_support_lead", q)
    assert approved["status"] == "approved"
    assert approved["approved_by"] == "human_support_lead"
    assert pending_count(q) == 0

    promoted = mark_promoted("AP-001", "mem-123", q)
    assert promoted["status"] == "promoted"
    assert promoted["memory_id"] == "mem-123"


def test_rejected_item_cannot_be_promoted(tmp_path):
    q = tmp_path / "queue.json"
    propose("T-002", "RET-SHIPPING-FEE-DEDUCT", "card", q)
    reject("AP-001", "human_support_lead", "policy mismatch", q)
    with pytest.raises(ValueError):
        approve("AP-001", "human_support_lead", q)


def test_unknown_id_raises(tmp_path):
    q = tmp_path / "queue.json"
    with pytest.raises(KeyError):
        approve("AP-999", "x", q)
