from melitra import review


def test_recap_and_back_edit_then_resume(monkeypatch, capsys):
    fields = ["users", "architecture", "checks"]
    questions = [{"id": key, "question": key + "?"} for key in fields]
    entries = iter(["Developers", "CLI", "/answers", "8", "1", "Teammates", "/back", "Service", "Unit tests"])
    monkeypatch.setattr(review, "prompt", lambda _: next(entries))
    values = review.interview_questions(questions, {}, panel_available=False)
    assert values == dict(users="Teammates", architecture="Service", checks="Unit tests")
    output = capsys.readouterr().out
    assert "✓ 1/3 · USERS — Developers" in output
    assert "2. architecture — CLI" in output
    assert output.count("◆ 3/3 · CHECKS") == 3
