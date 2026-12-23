import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

import pytest

from melitra import coding_session


@pytest.mark.parametrize("host", ["claude", "codex"])
def test_team_shares_each_turn_and_reviews_only_once(monkeypatch, host):
    monkeypatch.setattr(coding_session, "effective_settings", lambda _: Mock(participation="always"))
    body = "Use a queue.\n\nWhy\nOnly publish approved submissions.\n\nHow\nMark them pending.\n\nNext steps\nTest approval."
    ask = Mock(return_value={"answer": body})
    monkeypatch.setattr(coding_session, "invoke_template", ask)
    with TemporaryDirectory(prefix="melitra-session-") as folder:
        state = Path(folder) / "review.json"
        state.write_text(json.dumps({"team": [["first", "ChiefTechnicalMulti"], ["second", "WebDevMulti"]]}))
        def event(name, **values):
            return coding_session.session_review(host, {"hook_event_name": name, "session_id": "room", **values}, state)
        event("UserPromptSubmit", prompt="Build a food app.", turn_id="1")
        result = event("Stop", last_assistant_message="I propose moderation.", turn_id="1", tool_output="private")
        assert "decision" not in result
        context = result["systemMessage"] if host == "codex" else result["hookSpecificOutput"]["additionalContext"]
        assert "Use a queue." in context
        assert "one-line recommendation" in ask.call_args.args[2]
        assert "Why, How, and Next steps" in ask.call_args.args[2]
        assert context == f"Multi replies\n\nChiefTechnicalMulti\n{body}\n\nWebDevMulti\n{body}"
        assert event("Stop", last_assistant_message="The queue is ready.", turn_id="1", stop_hook_active=True) == {}
        next_turn = event("UserPromptSubmit", prompt="Now support offline reviews.", turn_id="2")
        if host == "codex":
            assert body in next_turn["hookSpecificOutput"]["additionalContext"]
        event("Stop", last_assistant_message="Here is my offline design.", turn_id="2")
        assert ask.call_count == 4
        for text in ("The queue is ready.", "Use a queue.", "Now support offline reviews.", "Here is my offline design."):
            assert text in ask.call_args.args[2]
        assert event("UserPromptSubmit", prompt="Keep this local.", turn_id="3") == {}
        assert event("Stop", last_assistant_message="private", turn_id="3") == {}
        assert ask.call_count == 4
    assert all("private" not in call.args[2] for call in ask.call_args_list)


def test_claude_displays_markdown_and_keeps_original_reply(monkeypatch):
    answer = "**Moderate first.**\n\n> **Why** — Keep the feed clean.\n>\n> **How**\n> - Queue reviews.\n\n**Next steps:** Test approval."
    monkeypatch.setattr(coding_session, "invoke_template", Mock(return_value={"answer": answer}))
    result, history = coding_session._team_review("claude", [("id", "WebDevMulti")], "Build it", "default")
    visible = result["hookSpecificOutput"]["additionalContext"]
    assert history == "WebDevMulti\n" + answer
    assert "**" not in visible and "> " not in visible
    for heading in ("Moderate first.", "Why", "How", "Next steps:"):
        assert "\x1b[1m" + heading + "\x1b[22m" in visible
    assert "▌" in visible and "• Queue reviews." in visible


@pytest.mark.parametrize("choice,team,ending", [
    ("1", ["ChiefTechnicalMulti"], "determine the system architecture."),
    ("2", ["WebDevMulti"], "prototype a single page for it."),
    *((choice, ["ChiefTechnicalMulti", "WebDevMulti"], "determine the system architecture and prototype a single page for it.")
      for choice in ("1,2", "2 1", "all")),
    ("3", ["ChiefTechnicalMulti", "WebDevMulti"], "determine the system architecture and prototype a single page for it."),
])
def test_food_review_task_matches_selected_team(monkeypatch, choice, team, ending):
    monkeypatch.setattr(coding_session.ui, "prompt", lambda _: choice)
    launch = Mock()
    monkeypatch.setattr(coding_session, "launch", launch)
    coding_session.choose_team("codex", [{"name": name} for name in ["WebDevMulti", "ChiefTechnicalMulti"]])
    host, selected, task = launch.call_args.args
    assert host == "codex"
    assert [row["name"] for row in selected] == team
    assert task.startswith("I am building a food review web app.")
    assert task.split("Help me ")[1] == ending


@pytest.mark.parametrize("host", ["claude", "codex"])
def test_melitra_session_guest_receives_shared_turns_until_removed(monkeypatch, host):
    from melitra import session, session_guests
    from melitra.discovery import InstalledMulti

    inputs = iter([f"/invite {host}", "Build a food app.", "Add offline support.",
                   f"/remove {host}", "Show the queue.", "/end"])
    monkeypatch.setattr(session.ui, "message_prompt", lambda _, **kwargs: next(inputs))
    monkeypatch.setattr(session.ui, "confirm", lambda _: True)
    monkeypatch.setattr(session_guests.shutil, "which", lambda name: "/bin/" + name)
    result = Mock(returncode=0, stdout="I suggest a moderation queue.")
    run = Mock(return_value=result)
    monkeypatch.setattr(session_guests.subprocess, "run", run)
    ask = Mock(return_value={"response": "Moderate before publishing."})
    monkeypatch.setattr(session.share, "ask", ask)
    session.run_session(InstalledMulti("skill_" + "1" * 32, "Reviewer"))
    assert ask.call_count == 3 and run.call_count == 2
    assert run.call_args.args[0][0] == "/bin/" + host
    assert all(call.kwargs["env"]["MELITRA_SESSION_GUEST"] == "1" for call in run.call_args_list)
    followup = run.call_args.kwargs["input"]
    for text in ("Build a food app.", "Moderate before publishing.", "I suggest a moderation queue.", "Add offline support."):
        assert text in followup
    assert "Show the queue." not in followup


def test_claude_team_opens_idle_and_start_shares_the_displayed_task(monkeypatch):
    monkeypatch.setattr(coding_session, "effective_settings", lambda _: Mock(participation="always"))
    monkeypatch.setattr(coding_session.shutil, "which", lambda _: "/bin/claude")
    monkeypatch.setattr(coding_session, "_handler", lambda _: {"command": "melitra hook claude"})
    ask = Mock(return_value={"answer": "Try a queue."})
    monkeypatch.setattr(coding_session, "invoke_template", ask)

    def run(args, *, env, check):
        assert "--" not in args
        config = json.loads(args[args.index("--settings") + 1])
        assert set(config["hooks"]) == {"SessionStart", "UserPromptSubmit", "Stop"}
        state = Path(env["MELITRA_SESSION_REVIEW"])

        def hook(event, **fields):
            return coding_session.session_review("claude", dict(hook_event_name=event, session_id="demo", **fields), state)

        welcome = hook("SessionStart")["systemMessage"]
        assert "WebDevMulti is working with you" in welcome and "Prototype a review form." in welcome
        ask.assert_not_called()
        first = hook("UserPromptSubmit", prompt="start")
        assert "Prototype a review form." in first["hookSpecificOutput"]["additionalContext"]
        hook("Stop", last_assistant_message="I'll start with the form.")
        assert "User: Prototype a review form." in ask.call_args.args[2]
        assert hook("UserPromptSubmit", prompt="start") == {}
        return Mock(returncode=0)

    monkeypatch.setattr(coding_session.subprocess, "run", run)
    coding_session.launch("claude", [{"id": "test", "name": "WebDevMulti"}], "Prototype a review form.")


def test_disclosures_keep_full_reply_and_only_fold_detail(tmp_path, monkeypatch):
    body = ("**Moderate first.**\n\n> **Why** — Only public after approval.\n>\n> **How** — Use a queue."
            "\n>\n> ~~~text\n> Why: part of the example\n> ~~~\n\n**Next steps:** Test approval.")
    monkeypatch.setattr(coding_session, "invoke_template", Mock(return_value={"answer": body}))
    (tmp_path / "reader-ready").touch()
    result, history = coding_session._team_review("claude", [("id", "WebDevMulti")], "Build it",
                                                 "default", 80, tmp_path, 2)
    preview = result["hookSpecificOutput"]["additionalContext"]
    assert "/multi-replies 2" in preview and "Moderate first." in preview and "Test approval." in preview
    assert "Only public after approval" not in preview and "Use a queue." not in preview
    parts = json.loads((tmp_path / "turn-2.json").read_text())[0]["parts"]
    assert [p["label"] for p in parts] == [None, "Why", "How", None]
    assert parts[1]["body"] == "Only public after approval."
    assert "Why: part of the example" in parts[2]["body"]
    assert (tmp_path / "turn-2.md").read_text() == history == "WebDevMulti\n" + body

@pytest.mark.parametrize("confirmed", [True, False])
def test_invite_team_together(monkeypatch, confirmed):
    from melitra import session, session_guests
    from melitra.discovery import InstalledMulti

    monkeypatch.setattr(session_guests, "participant", lambda name: InstalledMulti("template/" + name, name))
    confirm = Mock(return_value=confirmed)
    monkeypatch.setattr(session.ui, "confirm", confirm)
    members = []
    session._membership(members, "/invite", "ChiefTechnicalMulti, WebDevMulti", [])
    assert [m.name for m in members] == (["ChiefTechnicalMulti", "WebDevMulti"] if confirmed else [])
    assert "2 of your Melitra credits per question" in confirm.call_args.args[0]

def test_coding_host_accepts_three_distinct_multis(monkeypatch):
    names = ["ChiefTechnicalMulti", "WebDevMulti", "FounderMulti", "StayHumanMulti"]
    monkeypatch.setattr(coding_session.ui, "prompt", lambda _: "1,2,4")
    launch = Mock()
    monkeypatch.setattr(coding_session, "launch", launch)
    coding_session.choose_team("claude", [{"name": name} for name in names])
    assert [row["name"] for row in launch.call_args.args[1]] == [names[0], names[1], names[3]]


def test_two_assistants_cannot_join_together_or_in_separate_invites():
    from melitra import session
    from melitra.discovery import InstalledMulti

    for members, names in [([], "claude, codex"), ([InstalledMulti("codex", "Codex")], "Claude Code")]:
        with pytest.raises(ValueError, match="Choose one coding assistant"):
            session._membership(members, "/invite", names, [])


@pytest.mark.parametrize("consent", ["", "n", "y"])
def test_assistant_choice_never_falls_through_to_multi_chat(monkeypatch, tmp_path, consent):
    from melitra import session
    prompts = iter(["2", consent, ""])
    monkeypatch.setattr(coding_session.ui, "prompt", lambda _: next(prompts))
    launch = Mock(return_value=False)
    chat = Mock()
    monkeypatch.setattr(coding_session, "launch", launch)
    monkeypatch.setattr(session, "run_session", chat)
    review = {"cwd": str(tmp_path), "reviewer":{"revision_id":"skill_"+"a"*32,"kind":"owned","name":"Reviewer"},
              "feedback":"Keep the input boundary.", "question":"Review ingestion.", "task":"Implement it."}
    coding_session.continue_review(review, display=False)
    if consent == "y":
        assert launch.call_args.args[0] == "codex"
        assert launch.call_args.args[2] == review["task"]
    else:
        launch.assert_not_called()
    chat.assert_not_called()


@pytest.mark.parametrize("error, message", [
    (KeyboardInterrupt(), "Comparison skipped. Report: file://"),
    (coding_session.subprocess.CalledProcessError(1, "node"), "Comparison could not be created."),
])
def test_ctrl_c_or_failed_capture_after_the_assistant_skips_the_comparison(monkeypatch, tmp_path, capsys, error, message):
    (tmp_path / "comparison.html").write_text("<p>report</p>")
    def run(*args, **kwargs):
        raise error
    monkeypatch.setattr(coding_session.subprocess, "run", run)
    coding_session.finish_comparison(Path("wizard.cjs"), tmp_path / "data.json", {"directory": str(tmp_path)})
    assert message in capsys.readouterr().out


def test_implementation_offers_a_new_branch_and_shares_code_only_when_allowed(monkeypatch, tmp_path, capsys):
    from melitra import session
    run = coding_session.subprocess.run
    run(["git", "init", "-q", "-b", "docs-work", str(tmp_path)], check=True)
    (tmp_path / "notes.md").write_text("draft")
    prompts = iter(["1", "y", "y", "y"])
    monkeypatch.setattr(coding_session.ui, "prompt", lambda _: next(prompts))
    launch = Mock(return_value=False)
    monkeypatch.setattr(coding_session, "launch", launch)
    monkeypatch.setattr(session, "run_session", Mock())
    review = {"cwd": str(tmp_path), "reviewer":{"revision_id":"skill_"+"a"*32,"kind":"owned","name":"WebDevMulti"},
              "resumeId":"saved-review", "feedback":"Fix the link.", "question":"Review the landing page!", "task":"Implement it."}
    coding_session.continue_review(review, display=False)
    captured = capsys.readouterr()
    out = captured.out
    assert "[handoff_incomplete]" in captured.err and "melitra project --resume saved-review" in out
    assert "Changes will go on branch docs-work, which has 1 uncommitted file." in out
    assert "Switched to multi/review-the-landing-page. Uncommitted files came along." in out
    branch = run(["git", "branch", "--show-current"], cwd=tmp_path, capture_output=True, text=True).stdout
    assert branch.strip() == "multi/review-the-landing-page"
    task = launch.call_args.args[2]
    assert task.startswith("Implement it.") and "last 2,500 characters" in task and "WebDevMulti asks" in task
