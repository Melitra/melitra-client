from melitra.client import rejection_detail


def test_a_rejection_shows_melitras_reason_but_not_field_lists():
    reason = b'{"detail": "use has 41000 input tokens including instructions; the limit is 39000."}'
    assert rejection_detail(reason) == "use has 41000 input tokens including instructions; the limit is 39000."
    assert rejection_detail(b'{"detail": [{"loc": ["body", "attachment"], "msg": "Extra inputs"}]}') is None
    assert rejection_detail(b"not json") is None


def test_images_over_the_model_limit_are_refused_before_sending(tmp_path):
    import pytest
    from melitra.context import MAX_IMAGE_BYTES, attach_files

    header = b"\x89PNG\r\n\x1a\n"
    big, ok = tmp_path / "big.png", tmp_path / "ok.png"
    big.write_bytes(header + bytes(MAX_IMAGE_BYTES + 1 - len(header)))
    ok.write_bytes(header + bytes(MAX_IMAGE_BYTES - len(header)))
    with pytest.raises(ValueError, match="big.png is larger than 3.75 MB"):
        attach_files("Review it.", [big])
    assert attach_files("Review it.", [ok])[1]["format"] == "png"
