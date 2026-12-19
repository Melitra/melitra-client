import io

from melitra import replies


def test_escaped_title_is_bold_in_a_live_reply(monkeypatch):
    answer = r"\> \*\*Respect prefers-color-scheme as the default\*\*"
    output = io.StringIO()
    monkeypatch.setattr(replies, "interactive", lambda: True)
    monkeypatch.setattr(replies.sys, "stdout", output)
    monkeypatch.delenv("NO_COLOR", raising=False)
    replies.show_reply(answer)
    assert "\x1b[1mRespect prefers-color-scheme as the default\x1b[22m" in output.getvalue()
    assert "**" not in output.getvalue()
    fenced = "```md\n" + answer + "\n```"
    assert replies.normalize_quoted_titles(fenced) == fenced


def test_reply_details_toggle_and_close(monkeypatch, capsys):
    monkeypatch.setattr(replies, "interactive", lambda: True)
    frames = []
    keys = iter(["w", "h", "w", ""])

    def choose(_):
        frames.append(capsys.readouterr().out)
        return next(keys)

    monkeypatch.setattr("builtins.input", choose)
    replies.show_reply("**Recommendation**\n\n## Why\nEvidence.\n\n## How\nTry this.\n\n## Next steps\nReview.")
    assert ["Evidence." in frame for frame in frames] == [False, True, True, False]
    assert ["Try this." in frame for frame in frames] == [False, False, True, True]
    assert all("Review." in frame for frame in frames)


def test_redirected_reply_keeps_source(capsys):
    answer = r"\> \*\*Example\*\*" + "\n## Why\nEvidence."
    replies.show_reply(answer)
    assert capsys.readouterr().out == answer + "\n"
