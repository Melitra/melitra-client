"""Validate installed command routing through the host event boundary."""
import io
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest

from melitra import cli, host, share

AMP = "skill_" + "1" * 32
SECOND = "amp_" + "2" * 32


@pytest.fixture
def project(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(share, "ROOT", tmp_path / "user")
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".git").mkdir()
    monkeypatch.chdir(repo)
    share.access(AMP, "amp_trial_" + "x" * 43, name="Coach")
    request = Mock(return_value={"response": "Check the rollback plan."})
    monkeypatch.setattr(share, "request", request)
    capsys.readouterr()

    def command(*args, payload=None):
        capsys.readouterr()
        monkeypatch.setattr(sys, "argv", ["melitra", *args])
        data = json.dumps(payload).encode()
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(data)))
        cli.main()
        output = capsys.readouterr()
        if args[0] == "hook":
            assert output.err == ""
            return json.loads(output.out)
        return output.out

    event = {
        "cwd": str(repo), "hook_event_name": "UserPromptSubmit", "permission_mode": "plan",
        "prompt": "Review the release plan", "session_id": "session-private",
        "transcript_path": "transcript-private", "history": "history-private",
    }
    return command, event, request


@pytest.mark.parametrize("name", ["claude", "codex"])
def test_host_prompt_and_permissions(project, name):
    command, event, request = project
    result = command("hook", name, payload=event)
    output = result["hookSpecificOutput"]
    assert output["hookEventName"] == "UserPromptSubmit"
    assert "Check the rollback plan." in output["additionalContext"]
    assert "Stay in plan mode" in output["additionalContext"]
    assert result["systemMessage"] == "Coach"
    question = request.call_args.args[1]["prompt"]
    assert event["prompt"] + "\n\n[Melitra response guide" in question
    assert "private" not in question and event["cwd"] not in question
    assert request.call_args.kwargs["timeout"] < 45


def test_settings_and_permission_scoped_project_handoff(project):
    command, event, request = project
    command("settings", "participation", "manual")
    assert command("hook", "claude", payload=event) == {}
    event["prompt"] = "@Melitra --project review the checkout flow"
    result = command("hook", "claude", payload=event)
    instructions = result["hookSpecificOutput"]["additionalContext"]
    assert "confirmation" in instructions and f"melitra ask --multi {AMP} -" in instructions
    command("settings", "participation", "off", "--project")
    assert command("hook", "claude", payload=event) == {}
    request.assert_not_called()
    command("settings", "reset", "--project")
    event["prompt"] = "Ask Coach for feedback"
    command("hook", "claude", payload=event)
    request.assert_called_once()


def test_ambiguous_and_pinned_routing(project):
    command, event, request = project
    share.access(SECOND, "amp_live_" + "y" * 43, name="Other")
    assert "settings multi" in command("hook", "codex", payload=event)["systemMessage"]
    request.assert_not_called()
    command("settings", "amp", "Other", "--project")
    assert command("hook", "codex", payload=event)["systemMessage"] == "Other"
    command("ask", "review", "--json")
    assert SECOND.replace("amp_", "multi_") in request.call_args.args[0]
    command("ask", "--amp", "Coach", "review")
    assert AMP in request.call_args.args[0]
    command("use", "forget", SECOND)
    assert "settings multi" in command("hook", "codex", payload=event)["systemMessage"]
    assert request.call_count == 3


def test_no_duplicate_spend_or_error_leak(project):
    command, event, request = project
    event["turn_id"] = "turn-one"
    request.side_effect = TimeoutError("sensitive details")
    result = command("hook", "codex", payload=event)
    assert "sensitive" not in str(result) and "decision" not in result
    assert command("hook", "codex", payload=event) == {}
    request.assert_called_once()
    event["turn_id"] = "turn-two"
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(lambda _: host._claim_turn("codex", event), range(4))) == 1


def test_silent_events_do_not_spend(project):
    command, event, request = project
    for update in [{"prompt": "hello"}, {"hook_event_name": "Stop"}, {"prompt": "fix API_KEY=abc"},
                   {"permission_mode": [], "prompt": None}, {"prompt": "review " + "a" * 12000}]:
        assert "hookSpecificOutput" not in command("hook", "codex", payload=event | update)
    request.assert_not_called()


def test_claude_startup_is_local_and_user_visible_only(project):
    command, event, request = project
    startup = {"hook_event_name": "SessionStart", "cwd": event["cwd"], "source": "startup"}
    result = command("hook", "claude", payload=startup)
    assert set(result) == {"systemMessage"}
    assert result["systemMessage"] == "Coach · Automatic feedback"
    command("settings", "participation", "manual")
    assert "On request" in command("hook", "claude", payload=startup)["systemMessage"]
    command("settings", "participation", "off")
    assert command("hook", "claude", payload=startup) == {}
    request.assert_not_called()


def test_plan_mode_claude_prompt_replay(project):
    command, event, request = project
    event["prompt_id"] = "prompt-123"
    result = command("hook", "claude", payload=event)
    assert "Stay in plan mode" in result["hookSpecificOutput"]["additionalContext"]
    assert command("hook", "claude", payload=event) == {}
    request.assert_called_once()


@pytest.mark.parametrize("token", [
    "mbc_" + "a" * 43, "mfc_" + "b" * 43, "mtc_" + "c" * 43,
    "mlt_" + "a" * 16 + "_" + "x" * 43, "amp_trial_" + "t" * 43,
    "ak_" + "k" * 32, "sk_test_" + "q" * 32,
    "amp_live_" + "l" * 43, "amp_plugin_" + "p" * 43, "x" * 43, "a" * 64,
])
def test_first_party_secrets_stop_before_hosted_work(project, token):
    command, event, request = project
    for intro in ("Review this plan", "@Melitra --board team --max-credits 3 review"):
        assert command("hook", "codex", payload=event | {"prompt": f"{intro} {token}"}) == {}
    request.assert_not_called()
    assert command("hook", "codex", payload=event)["systemMessage"] == "Coach"
    request.assert_called_once()


def test_explicit_claude_request_displays_full_answer(project):
    command, event, request = project
    event["prompt"] = "@Coach review this plan"
    answer = "First point.\n" + "More detail. " * 400
    request.return_value = {"response": answer}
    assert command("hook", "claude", payload=event)["systemMessage"] == "Coach\n\n" + answer
    request.assert_called_once()


@pytest.mark.parametrize("name", ["claude", "codex"])
def test_session_guest_turns_skip_the_user_wide_hook(project, monkeypatch, name):
    # An invited guest loads the user's host settings, so this hook also sees its turn.
    command, event, request = project
    monkeypatch.setenv("MELITRA_SESSION_GUEST", "1")
    assert command("hook", name, payload=event) == {}
    request.assert_not_called()
