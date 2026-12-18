"""Local history never needs a network request or access token."""
import argparse
import os
import re
import sys
from unittest.mock import Mock

import pytest

from melitra import history, session, share
from melitra.discovery import Amp

AMP = "amp_" + "1" * 32
TURNS = [{"role": "user", "content": "private prompt"}, {"role": "assistant", "content": "advice"}]


@pytest.fixture
def profile(tmp_path, monkeypatch):
    monkeypatch.setattr(share, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "stdin", Mock(isatty=Mock(return_value=True)))
    monkeypatch.setattr(share, "ask", Mock(return_value={"response": "advice"}))
    return tmp_path / "history.sqlite3"


def command(*args):
    parser = argparse.ArgumentParser()
    history.register_history(parser.add_subparsers(dest="command"))
    history.history_command(parser.parse_args(["history", *args]))


def run_session(monkeypatch, *messages, saved=None):
    monkeypatch.setattr(session.ui, "message_prompt", Mock(side_effect=[*messages, "/exit"]))
    session.run_session(Amp(AMP, "Coach"), saved)


def test_default_in_memory_even_when_listing(profile, monkeypatch):
    run_session(monkeypatch, "/save", "unsaved")
    command("list")
    assert not profile.exists()
    assert share.ask.call_count == 1


def test_save_resume_clear_and_local_controls(profile, monkeypatch, capsys):
    run_session(monkeypatch, "private prompt", "/save", "unsaved")
    session_id = re.search(r"--resume ([0-9a-f]+)", capsys.readouterr().err)[1]
    if os.name == "posix":
        assert profile.stat().st_mode & 0o077 == 0
    saved = history.load_session(session_id)
    assert saved.identifier == AMP
    assert saved.turns == TURNS
    command("list")
    listing = capsys.readouterr().out
    assert session_id in listing and AMP in listing and "private prompt" not in listing
    command("show", session_id)
    assert "private prompt" in capsys.readouterr().out
    run_session(monkeypatch, "continue", "/save", "/clear", "fresh", "/save", saved=saved)
    assert "private prompt" in share.ask.call_args_list[-2].args[1]
    assert "private prompt" not in share.ask.call_args.args[1]
    assert len(history.load_session(session_id).turns) == 4
    command("delete", session_id)
    with pytest.raises(ValueError, match="not found"):
        history.load_session(session_id)
    command()
    listing = capsys.readouterr().out
    assert session_id not in listing and len(listing.splitlines()) == 1
    assert share.ask.call_count == 4


def test_no_accidental_overwrite_or_cross_amp_replay(profile):
    saved = history.save_session(AMP, TURNS)
    with pytest.raises(ValueError, match="original Multi"):
        session.run_session(Amp("amp_" + "2" * 32, "Other"), saved)
    share.ask.assert_not_called()
    updated = history.save_session(AMP, TURNS * 2, saved)
    with pytest.raises(ValueError, match="changed"):
        history.save_session(AMP, TURNS, saved)
    assert history.load_session(saved.session_id) == updated
    command("delete", updated.session_id)
    with pytest.raises(ValueError, match="deleted"):
        history.save_session(AMP, TURNS, updated)


def test_invalid_ids_and_symlink_rejected(profile):
    with pytest.raises(ValueError, match="saved session ID"):
        command("delete", "../access/secret")
    profile.symlink_to(profile.parent / "target")
    with pytest.raises(ValueError, match="regular history file"):
        history.save_session(AMP, TURNS)
    assert not profile.resolve().exists()


def test_corrupt_history_preserved(profile):
    profile.write_bytes(b"unreadable")
    profile.chmod(0o600)
    with pytest.raises(RuntimeError, match="local history"):
        command()
    assert profile.read_bytes() == b"unreadable"


def test_cli_resumes_with_original_amp_only(profile, monkeypatch):
    from melitra import cli

    access = profile.parent / "access"
    access.mkdir()
    (access / AMP).touch()
    other = "amp_" + "2" * 32
    (access / other).touch()
    saved = history.save_session(AMP, TURNS)
    argv = ["melitra", "session", "--resume", saved.session_id]
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr(session.ui, "message_prompt", Mock(side_effect=["follow up", "/exit"]))
    cli.main()
    assert share.ask.call_args.args[0] == AMP
    assert "private prompt" in share.ask.call_args.args[1]
    assert history.load_session(saved.session_id).turns == TURNS
    monkeypatch.setattr(sys, "argv", [*argv, "--amp", other])
    with pytest.raises(SystemExit):
        cli.main()
    assert share.ask.call_count == 1
