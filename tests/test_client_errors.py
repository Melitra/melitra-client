from melitra.client import rejection_detail


def test_a_rejection_shows_melitras_reason_but_not_field_lists():
    reason = b'{"detail": "use has 41000 input tokens including instructions; the limit is 39000."}'
    assert rejection_detail(reason) == "use has 41000 input tokens including instructions; the limit is 39000."
    assert rejection_detail(b'{"detail": [{"loc": ["body", "attachment"], "msg": "Extra inputs"}]}') is None
    assert rejection_detail(b"not json") is None
