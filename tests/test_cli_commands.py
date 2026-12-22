"""Exercise the argument parser and transport boundary together."""
import io
import json
import sys
from unittest.mock import Mock

import pytest

from melitra import cli, multi_names, share, ui

IDENTIFIER = "skill_" + "a" * 32
TOKEN = "amp_trial_" + "x" * 43


@pytest.fixture
def invoke(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(share, "ROOT", tmp_path)
    # Scripted stdin cannot drive full-screen prompts, which read the real terminal.
    # Without this, results depend on the TERM of the shell running the tests.
    monkeypatch.setenv("TERM", "dumb")
    monkeypatch.setattr(ui, "message_prompt", lambda label, suggestion=None, **kwargs: ui.prompt(label))
    request = Mock(return_value={"response": "Try a smaller change."})
    monkeypatch.setattr(share, "request", request)

    def command(*args, stdin="", tty=False):
        stream = io.StringIO(stdin)
        stream.isatty = lambda: tty
        monkeypatch.setattr(sys, "stdin", stream)
        monkeypatch.setattr(sys, "argv", ["melitra", *args])
        cli.main()
        return capsys.readouterr()

    return command, request


def test_welcome_help_and_installed_session(invoke, tmp_path, monkeypatch):
    command, request = invoke
    monkeypatch.chdir(tmp_path)
    assert "melitra use access" in command().out
    assert "--stdin" in command("help", "ask").out
    result = command("use", "access", "--name", "ChiefTechnicalMulti", stdin=f"{IDENTIFIER}.{TOKEN}")
    assert "Run melitra to start a session" in result.err
    assert "ChiefTechnicalMulti" in command().out
    assert "ChiefTechnicalMulti ▾ Configs" in command("configs").out
    result = command("session", stdin="/configs\nfirst\nwhy?\n/end\n", tty=True)
    assert "ChiefTechnicalMulti · Session" in result.err
    assert str(tmp_path) in result.err
    assert "1 creator credit" in result.err
    assert "prior turns" in result.err
    assert TOKEN not in result.out + result.err
    assert request.call_count == 2
    assert "Try a smaller change." in request.call_args.args[1]["prompt"]


def test_default_terminal_session(invoke, monkeypatch, tmp_path):
    command, request = invoke
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    share.access(IDENTIFIER, TOKEN, name="Coach")
    result = command(stdin="First question\nFollow up\n/end\n", tty=True)
    assert "Coach · Session" in result.err
    assert request.call_count == 2
    assert "First question" in request.call_args.args[1]["prompt"]
    assert "Follow up" in request.call_args.args[1]["prompt"]


def test_session_help_and_legacy_multiplayer_command(invoke):
    command, request = invoke
    help_text = command("help").out + command("help", "ask").out
    assert "Start a session" in help_text and "/invite" in help_text
    assert "--multiplayer" not in help_text and "--board" not in help_text
    assert "pedalboard" not in help_text and "jam" not in help_text
    assert command("pedalboard", "list").err == command("multiplayer", "list").err
    request.assert_not_called()


def test_script_output_and_legacy_request(invoke):
    command, request = invoke
    command("use", "access", "--name", "Coach", "--json", stdin=f"{IDENTIFIER}.{TOKEN}")
    assert json.loads(command("list", "--json").out)["amps"] == [{"name": "Coach", "id": IDENTIFIER}]
    result = command("ask", "--amp", "coach", "--stdin", "Review", "--events", stdin="patch")
    assert json.loads(result.out)["response"] == "Try a smaller change."
    assert [json.loads(line)["event"] for line in result.err.splitlines()] == [
        "started", "request_started", "request_completed", "completed"
    ]
    assert "patch\n\n[Melitra response guide" in request.call_args.args[1]["prompt"]
    assert command("use", "list").out.strip() == IDENTIFIER
    result = command("use", "request", IDENTIFIER, "hello")
    assert request.call_args.args[1]["prompt"].startswith("hello\n\n[Melitra response guide")
    assert result.out.strip() == "Try a smaller change."
    result = command("ask", "hello")
    assert "Asking Coach" in result.err
    assert result.out.strip() == "Try a smaller change."
    assert request.call_args.args[1]["prompt"].startswith("hello\n\n[Melitra response guide")


def test_ask_requires_one_question_and_session_requires_terminal(invoke):
    command, request = invoke
    with pytest.raises(SystemExit):
        command("ask", tty=True)
    with pytest.raises(SystemExit):
        command("session", stdin="a question")
    with pytest.raises(SystemExit):
        command("ask", "--resume", "abc", tty=True)
    request.assert_not_called()
    assert "/participants" in command("help", "session").out


def test_invite_and_remove_with_shared_history(invoke):
    command, request = invoke
    other = "amp_" + "b" * 32
    share.access(IDENTIFIER, TOKEN, name="Coach")
    share.access(other, "amp_live_" + "y" * 43, name="Designer")
    messages = [
        "First", "/invite Designer", "n", "Second", "/invite Designer", "y",
        "/participants", "/invite Designer", "Together", "/remove Designer",
        "/remove Coach", "Alone", "/end",
    ]
    result = command("session", "--amp", "Coach", stdin="\n".join(messages) + "\n", tty=True)
    assert "Coach + Designer · Multiplayer session · 3 creator credits" in result.err
    assert "already in this session" in result.err
    assert "Designer left" in result.err
    assert request.call_count == 5
    invited = [call.args[1]["prompt"] for call in request.call_args_list if other.replace("amp_", "multi_") in call.args[0]]
    assert len(invited) == 1
    assert all(word in invited[0] for word in ("First", "Second", "Together"))
    assert "Alone" not in invited[0]
    assert "Designer" in request.call_args.args[1]["prompt"]
    assert "Designer\nTry a smaller change." in result.out


@pytest.mark.parametrize("entry", [(), ("--login",)])
def test_first_run_without_project_opens_ask_without_spending(invoke, monkeypatch, tmp_path, entry):
    from melitra import hosted_templates

    command, request = invoke
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    login = Mock()
    monkeypatch.setattr(cli, "authorize", login)
    catalog = Mock(return_value={"amps": [
        {"id": share.SPONSORED, "name": "ChiefTechnicalMulti", "kind": "template",
         "description": "System design coaching.", "published": True, "available": True}]})
    monkeypatch.setattr(hosted_templates, "api", catalog)
    monkeypatch.setattr(cli, "login", Mock())
    monkeypatch.setattr(cli, "credits", Mock())
    monkeypatch.setenv("COLUMNS", "80")
    result = command(*entry, stdin=("a\n1\n\n" if entry else "\na\n1\n\n"), tty=True)
    assert result.err.index("Melitra Multi  v") < result.err.index("Choose a pre-built Multi")
    if not entry:
        assert result.err.index("Melitra Multi  v") < result.err.index("Sign-in")
    assert "Choose a pre-built Multi" in result.err
    assert str(tmp_path.resolve()) in result.err
    assert "tara" not in (result.out + result.err).replace(str(tmp_path.resolve()), "").casefold()
    login.assert_called_once_with("login")
    assert "ChiefTechnicalMulti — System design coaching." in result.out
    assert "multiplayer session" not in result.out
    assert catalog.call_count == 1
    assert catalog.call_args.args == ("/companion-amps",)
    request.assert_not_called()
    assert not cli.installed_multis()


@pytest.mark.parametrize("host_choice,host", [("1", "claude"), ("2", "codex")])
def test_first_run_reviews_project_before_handoff(invoke, monkeypatch, host_choice, host):
    from melitra import hosted_templates

    command, _ = invoke
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(cli, "authorize", Mock())
    rows = [{"id": "skill_" + digit * 32, "name": name, "kind": "template",
             "published": True, "available": True}
            for digit, name in [("1", "FounderMulti"), ("2", "WebDevMulti")]]
    api = Mock(side_effect=[{"amps": rows}, {"answer": "Ship it."}])
    monkeypatch.setattr(hosted_templates, "api", api)
    connect = Mock()
    monkeypatch.setattr("melitra.coding_session.launch", connect)
    balance = Mock(side_effect=lambda: print("Balance checked"))
    monkeypatch.setattr(cli, "credits", balance)
    review = {"reviewer":{"revision_id":rows[1]["id"],"name":"WebDevMulti","kind":"template"},
              "task":"Use the selected design references.", "cwd":str(cli.Path.cwd()),
              "question":"Review the header.", "feedback":"Use the project colors."}
    wizard = Mock(return_value=review)
    monkeypatch.setattr(cli, "project_wizard", wizard)
    folder_choice = "p" if host == "claude" else ""
    result = command(stdin=f"\n{folder_choice}\n{host_choice}\ny\n\n\n", tty=True)
    wizard.assert_called_once_with(guided=True, choose_folder=bool(folder_choice))
    assert str(cli.Path.cwd()) in result.out
    api.assert_not_called()
    assert balance.call_count == 1
    assert "Proceed with implementation?" in result.out
    assert connect.call_args.kwargs == {"guided": True, "implement":True}
    chosen, team, task = connect.call_args.args
    assert (chosen, team, task) == (host, [{"id":rows[1]["id"],"name":"WebDevMulti","kind":"template"}], review["task"])



def test_fresh_list_alias_signs_in_before_listing(invoke, monkeypatch):
    from melitra import client, hosted_templates
    from melitra.credentials import save_secret

    command, _ = invoke
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(client, "login", lambda: save_secret(
        client.ROOT, client.ROOT / "builder-token", "mbc_" + "x" * 43))
    monkeypatch.setattr(client, "request", Mock(return_value={"authorized": True, "compute_mode": "own"}))
    monkeypatch.setattr(hosted_templates, "api", Mock(return_value={"amps": [
        {"id": IDENTIFIER, "name": "WebDevMulti", "kind": "template", "published": True, "available": True}]}))
    result = command("--list", tty=True)
    assert "WebDevMulti" in result.out
    assert "Add a Multi" not in result.err


def test_pre_built_multi_has_no_sponsored_command_or_installation(invoke):
    command, request = invoke
    with pytest.raises(SystemExit):
        command("chieftechnicalmulti", "What would you cut?")
    with pytest.raises(ValueError, match="melitra templates ChiefTechnicalMulti"):
        share.access(share.SPONSORED, TOKEN)
    assert "Available with browser sign-in" not in command("list").out
    request.assert_not_called()


@pytest.mark.parametrize("template", ["interactive", "script", "pilot"])
def test_examples_fill_names_and_use_own_credits(invoke, template):
    command, _ = invoke
    output = command("examples", template).out
    assert "{{" not in output and "tara" not in output.casefold() and "sponsor" not in output.casefold()
    if template != "script":
        assert "melitra examples pilot" in command("examples").out


def test_pre_built_names_come_from_one_module():
    assert multi_names.TEMPLATE_COMMAND == 'melitra templates ChiefTechnicalMulti "Question"'
    assert not hasattr(multi_names, "SPONSORED_ROUTE")
    assert share.SPONSORED == multi_names.SPONSORED_MULTI_ID == "skill_efbd946edeed8ba0ed79c01f4f7a4823"
    assert multi_names.TEMPLATE_NAMES[multi_names.WEB_DEV_MULTI_ID] == "WebDevMulti"
    assert multi_names.TEMPLATE_NAMES[multi_names.STAY_HUMAN_MULTI_ID] == "StayHumanMulti"


@pytest.mark.parametrize("keys,expected", [
    ("\r", ""),
    ("\t more\r", "A suggested question? more"),
    ("A sug\t\r", "A suggested question?"),
    ("My question\t\r", "My question"),
    ("\x1b[200~Review this:\r\n  first\r\rsecond\n/end\x1b[201~ please\r",
     "Review this:\n  first\n\nsecond\n/end please"),
])
def test_template_question_edits_before_sending(monkeypatch, keys, expected):
    from prompt_toolkit.application import create_app_session
    from prompt_toolkit.input import create_pipe_input
    from prompt_toolkit.output import DummyOutput
    from melitra import ui

    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setenv("TERM", "xterm-256color")
    with create_pipe_input() as keyboard, create_app_session(input=keyboard, output=DummyOutput()):
        keyboard.send_text(keys)
        assert ui.template_question("A suggested question?") == expected

def test_saved_sign_in_opens_menu_and_skips_first_question(invoke, monkeypatch, private_melitra_home):
    command, _ = invoke
    private_melitra_home.mkdir()
    (private_melitra_home / "builder-token").touch(mode=0o600)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    authorize = Mock()
    monkeypatch.setattr(cli, "authorize", authorize)
    monkeypatch.setattr(cli, "published_templates", lambda: [{"name": "WebDevMulti"}])
    launch = Mock()
    monkeypatch.setattr("melitra.coding_session.launch", launch)
    result = command(stdin="4\n1\n2\n1\n", tty=True)
    assert "1  Getting started" in result.out
    authorize.assert_called_once_with("login")
    assert launch.call_args.args[0] == "codex"


@pytest.mark.parametrize("inputs, authorized", [("/menu\n", False), ("\n/menu\n", True),
                                                ("\n1\n/menu\n", True)])
def test_menu_escape_before_paid_request(invoke, monkeypatch, inputs, authorized):
    command, _ = invoke
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    auth = Mock()
    monkeypatch.setattr(cli, "authorize", auth)
    monkeypatch.setattr(cli, "credits", Mock())
    monkeypatch.setattr("melitra.hosted_templates.published_templates", lambda: [{"name": "WebDevMulti"}])
    ask = Mock()
    monkeypatch.setattr("melitra.hosted_templates.ask_template", ask)
    result = command(stdin=inputs + "q\n", tty=True)
    assert "1  Getting started" in result.out
    assert "○ Start multiplayer session with Multis" in result.err
    assert auth.called == authorized
    ask.assert_not_called()


def test_menu_ask_one_and_open_melitra_session(invoke, monkeypatch):
    command, _ = invoke
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    monkeypatch.setattr(cli, "authorize", Mock())
    monkeypatch.setattr(cli, "credits", Mock())
    monkeypatch.setattr(cli, "published_templates", lambda: [{"name": "WebDevMulti", "id": IDENTIFIER}])
    ask = Mock()
    monkeypatch.setattr("melitra.hosted_templates.ask_template", ask)
    session = Mock()
    monkeypatch.setattr(cli, "run_session", session)
    result = command("menu", stdin="2\n1\nHow should I prototype this?\n4\n2\n", tty=True)
    assert ask.call_args.args[1:] == (IDENTIFIER, "How should I prototype this?", False)
    assert "Work in Claude Code or Codex with your Multis" in result.out
    session.assert_called_once_with(None)


def test_use_request_with_two_pdfs(invoke, tmp_path):
    from base64 import b64decode
    from pathlib import Path

    command, request = invoke
    pdf = Path(__file__).parent / "fixtures" / "source-note.pdf"
    second = tmp_path / "second.pdf"
    second.write_bytes(pdf.read_bytes())
    share.access(IDENTIFIER, TOKEN)
    command("use", "request", IDENTIFIER, "Compare", "--file", str(pdf), "--file", str(second), "--json")
    files = request.call_args.args[1]["attachment"]
    assert [b64decode(file["data"]) for file in files] == [pdf.read_bytes(), second.read_bytes()]


def test_build_reads_all_selected_pdf_pages(tmp_path, monkeypatch):
    from pathlib import Path
    from melitra import builder

    pdf = Path(__file__).parent / "fixtures" / "source-note.pdf"
    second = tmp_path / "second.pdf"
    second.write_bytes(pdf.read_bytes())
    note = tmp_path / "notes.md"
    note.write_text("Third source")
    build = object.__new__(builder.Build)
    build.data, build.web = {"stage": "sources", "sources": []}, {}
    saved = {}
    def save(title, text):
        saved[title] = text
        return {"artifactId": title, "state": "queued"}
    monkeypatch.setattr(build, "save_source", save)
    monkeypatch.setattr(build, "save", lambda *_: None)
    monkeypatch.setattr(build, "process_sources", lambda budget: True)
    monkeypatch.setattr(builder, "scripted", lambda: True)
    assert build.sources([pdf, second, note], budget=3)
    assert saved[pdf.name] == saved[second.name] == "First page: sample intake.\nSecond page: sample review."
    assert saved[note.name] == "Third source"


@pytest.mark.parametrize("term,depth,expected", [
    ("xterm-256color", "", ("38;5;223", "38;5;214", "38;5;94", "48;5;94")),
    ("xterm-256color", "truecolor", ("38;2;255;231;162", "38;2;248;175;42", "48;2;137;88;35")),
])
def test_amplie_uses_warm_terminal_palette(monkeypatch, term, depth, expected):
    from melitra.amplie import session_bee

    monkeypatch.setenv("TERM", term)
    monkeypatch.setenv("COLORTERM", depth)
    art = "".join(session_bee(True))
    assert all(code in art for code in expected)
    if not depth:
        assert "38;2;" not in art and "48;2;" not in art

