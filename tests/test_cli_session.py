"""Shared Amp conversation and input handling, with no live invocations."""
import io
import json
import sys
from unittest.mock import Mock

import pytest

from melitra import session
from melitra.discovery import Amp
from melitra.events import InputRequired
from melitra.response_style import MAX_PROMPT_CHARS, style_prompt


@pytest.fixture
def ask(monkeypatch):
    invoke = Mock(return_value={"response": "First answer"})
    monkeypatch.setattr(session.share, "ask", invoke)
    monkeypatch.setattr(sys, "stdin", Mock(isatty=Mock(return_value=True)))
    return invoke


def test_followups_only_include_successful_turns(monkeypatch, ask, capsys):
    ask.side_effect = [{"response": "First answer"}, RuntimeError("Request failed"),
                       {"response": "Next answer"}, {"response": "Fresh answer"}]
    messages = [" ", "first", "failed", "what next?", "/clear", "fresh", "/exit"]
    monkeypatch.setattr(session.ui, "message_prompt", Mock(side_effect=messages))
    session.run_session(Amp("amp", "Coach"))
    assert ask.call_count == 4
    prompt = ask.call_args_list[2].args[1]
    assert json.loads(prompt.splitlines()[1]) == [
        {"role": "user", "content": "first"},
        {"role": "assistant", "content": "First answer"},
        {"role": "user", "content": "what next?"},
    ]
    assert ask.call_args.args == ("amp", style_prompt("fresh"))
    assert "Request failed" in capsys.readouterr().err


@pytest.mark.parametrize("stop", [EOFError, KeyboardInterrupt, "/quit"])
def test_end_session_without_sending(monkeypatch, ask, stop):
    monkeypatch.setattr(session.ui, "message_prompt", Mock(side_effect=[stop]))
    session.run_session(Amp("amp", "Coach"))
    ask.assert_not_called()


def test_full_session_can_be_cleared(monkeypatch, ask, capsys):
    messages = ["a" * MAX_PROMPT_CHARS, "too much", "/clear", "fresh", "/exit"]
    monkeypatch.setattr(session.ui, "message_prompt", Mock(side_effect=messages))
    session.run_session(Amp("amp", "Coach"))
    assert ask.call_count == 2
    assert ask.call_args.args == ("amp", style_prompt("fresh"))
    assert "12,000" in capsys.readouterr().err


@pytest.mark.parametrize("prompt", [None, "-"])
def test_pipe_is_a_single_request(monkeypatch, ask, prompt):
    text = "first\n/exit\nsecond\n"
    monkeypatch.setattr(sys, "stdin", io.StringIO(text))
    assert session.run_ask("amp", prompt, True) == ask.return_value
    ask.assert_called_once_with("amp", style_prompt(text), True)


def test_explicit_context_only(monkeypatch, ask):
    stream = io.StringIO("diff")
    monkeypatch.setattr(sys, "stdin", stream)
    session.run_ask("amp", "review")
    assert stream.tell() == 0
    ask.assert_called_once_with("amp", style_prompt("review"), False)
    session.run_ask("amp", "review", read_stdin=True)
    assert ask.call_args.args[1] == style_prompt("review\n\nContext from stdin:\ndiff")


@pytest.mark.parametrize("prompt, read_stdin", [(None, False), ("-", False), ("review", True)])
def test_missing_script_input_never_prompts_or_spends(monkeypatch, ask, prompt, read_stdin):
    with pytest.raises(InputRequired):
        session.run_ask("amp", prompt, True, read_stdin=read_stdin)
    monkeypatch.setattr(sys, "stdin", io.StringIO("  \n"))
    with pytest.raises(InputRequired):
        session.run_ask("amp", prompt, True, read_stdin=read_stdin)
    ask.assert_not_called()


def test_oversized_context_never_truncated_or_sent(monkeypatch, ask):
    monkeypatch.setattr(sys, "stdin", io.StringIO("x" * MAX_PROMPT_CHARS))
    with pytest.raises(ValueError, match="12,000"):
        session.run_ask("amp", "review", read_stdin=True)
    ask.assert_not_called()


def test_session_paste_with_command_lines_is_one_turn(monkeypatch):
    from prompt_toolkit.application import create_app_session
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput

    monkeypatch.setenv("TERM", "xterm-256color")
    ask = Mock(return_value={"response": "Advice"})
    monkeypatch.setattr(session.share, "ask", ask)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    with create_pipe_input() as keyboard, create_app_session(input=keyboard, output=DummyOutput()):
        def answer(*args, **kwargs):
            keyboard.send_text("/end\r")
            return {"response": "Advice"}

        ask.side_effect = answer
        keyboard.send_text("\x1b[200~/invite Claude\r\n\r\n  explain this\r/end\x1b[201~ please\r")
        session.run_session(Amp("amp", "Coach"))
    ask.assert_called_once()
    (identifier, prompt), options = ask.call_args
    pasted, guidance = prompt.split("\n\n[", 1)
    assert identifier == "amp"
    assert pasted == "/invite Claude\n\n  explain this\n/end please"
    assert "Markdown headings for Why, How, and Next steps" in guidance
    assert options == {"show_cost": False}


def test_session_shortcuts_dispatch_without_sending_to_participants(monkeypatch, ask):
    from melitra import cli

    helpers = {}
    for name in ("ask_one_multi", "open_assistant", "interactive_menu"):
        helpers[name] = Mock()
        monkeypatch.setattr(cli, name, helpers[name])
    login = Mock()
    monkeypatch.setattr(session.client, "login", login)
    balance = Mock(side_effect=["Sign in to see credits", *["11 credits left"] * 4])
    monkeypatch.setattr(session, "session_balance", balance)
    prompt = Mock(side_effect=["/login", "/ask", "/open-assistant", "/get-started", "/end"])
    monkeypatch.setattr(session.ui, "message_prompt", prompt)
    session.run_session(Amp("amp", "Coach"))
    login.assert_called_once_with()
    helpers["ask_one_multi"].assert_called_once_with()
    helpers["open_assistant"].assert_called_once_with()
    helpers["interactive_menu"].assert_called_once_with(guide=True, in_session=True)
    assert "/login" in prompt.call_args_list[0].kwargs["right_hint"]
    assert "/get-started" in prompt.call_args_list[1].kwargs["right_hint"]
    ask.assert_not_called()
