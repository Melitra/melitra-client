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


def test_actions_last_and_repeated_disclosures_toggle_independently(monkeypatch, capsys):
    monkeypatch.setattr(replies, "interactive", lambda: True)
    monkeypatch.setenv("NO_COLOR", "1")
    keys = iter(["2", ""])
    frames = []
    def read(_):
        frames.append(capsys.readouterr().out)
        return next(keys)
    monkeypatch.setattr("builtins.input", read)
    replies.show_reply("## Note one\n**Why:** First reason\n## Note two\n- **How to fix:** Second detail\n## Next steps\nRun tests.")
    assert frames[0].index("Note two") < frames[0].index("Next steps")
    assert "Run tests." in frames[0] and "Note two" in frames[0]
    assert "Second detail" not in frames[0] and "Second detail" in frames[1]
    assert "First reason" not in frames[1]


def test_feedback_questions_precede_folded_notes_and_next_steps_close(monkeypatch, capsys):
    monkeypatch.setattr(replies, "interactive", lambda: True)
    frames = []
    keys = iter(["1", ""])
    def read(_):
        frames.append(capsys.readouterr().out)
        return next(keys)
    monkeypatch.setattr("builtins.input", read)
    replies.show_reply("## Supporting notes\nImplementation detail.\n## Questions for you\nWhere?\n## Next steps\nTrace parsing.")
    assert frames[0].index("Where?") < frames[0].index("▸ Supporting notes [1]") < frames[0].index("Trace parsing.")
    assert "Implementation detail." not in frames[0]
    assert "Implementation detail." in frames[1]


def test_qualified_next_step_heading_closes_the_reply():
    answer = ("## What I can say from tokens.css alone\n\n**Tokens are well structured**\n\n"
              "### Why\nThey group color.\n\n### How\nKeep the names.\n\n"
              "## Next step this week\n\nShare the landing page component.")
    parts = replies.reply_parts(answer, display=True)
    assert [part["label"] for part in parts] == [None, "Why", "How", "Next steps"]
    assert "Share the landing page component." in parts[-1]["body"]
