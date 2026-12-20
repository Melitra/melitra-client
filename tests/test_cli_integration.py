"""Exercise user hook installation in isolated host profiles."""
import argparse
import json
import os
import shlex
import subprocess
import sys
from unittest.mock import Mock

import pytest

from melitra import integration

pytestmark = pytest.mark.skipif(os.name != "posix", reason="POSIX command hooks")


@pytest.fixture
def profile(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    binary = tmp_path / "my cli's $directory" / "melitra"
    binary.parent.mkdir()
    binary.touch(mode=0o700)
    monkeypatch.setattr(sys, "argv", [str(binary)])
    parser = argparse.ArgumentParser()
    integration.register_integration(parser.add_subparsers(dest="command"))

    def run(*args):
        integration.integration_command(parser.parse_args(args))

    return run


@pytest.mark.parametrize("host, filename", [("codex", "hooks.json"), ("claude", "settings.json")])
def test_register_reinstall_remove(profile, tmp_path, monkeypatch, capsys, host, filename):
    path = tmp_path / host / filename
    path.parent.mkdir()
    other = {"type": "command", "command": "/other/melitra hook " + host}
    existing = {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "other"}]}], "UserPromptSubmit": [{"hooks": [other]}]}, "other": 123}
    path.write_text(json.dumps(existing))
    profile("connect", host, "--yes")
    config = json.loads(path.read_text())
    if host == "claude":
        startup = config["hooks"]["SessionStart"][-1]
        assert startup["matcher"] == "startup|resume"
        assert startup["hooks"][0]["command"] == config["hooks"]["UserPromptSubmit"][-1]["hooks"][0]["command"]
    group = config["hooks"]["UserPromptSubmit"][-1]
    handler, = group["hooks"]
    assert shlex.split(handler["command"].removeprefix(integration._GUEST_GUARD)) == [sys.argv[0], "hook", host]
    assert handler["timeout"] == 45
    output = capsys.readouterr().err
    assert "creator pays" in output
    assert "/hooks" in output
    if host == "codex":
        assert "trust" in output
    inode = path.stat().st_ino
    profile("connect", host, "--yes")
    assert path.stat().st_ino == inode
    moved = tmp_path / "melitra"
    moved.touch(mode=0o700)
    monkeypatch.setattr(sys, "argv", [str(moved)])
    profile("connect", host, "--yes")
    groups = json.loads(path.read_text())["hooks"]["UserPromptSubmit"]
    assert len(groups) == 2
    assert shlex.split(groups[-1]["hooks"][0]["command"].removeprefix(integration._GUEST_GUARD))[0] == str(moved)
    profile("disconnect", host)
    profile("disconnect", host)
    assert json.loads(path.read_text()) == existing


def test_consent_before_writing(profile, tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "stdin", Mock(isatty=Mock(return_value=False)))
    with pytest.raises(ValueError, match="--yes"):
        profile("connect", "codex")
    monkeypatch.setattr(sys, "stdin", Mock(isatty=Mock(return_value=True)))
    monkeypatch.setattr(integration, "confirm", lambda _: False)
    profile("connect", "codex")
    profile("disconnect", "codex")
    assert not (tmp_path / "codex").exists()
    monkeypatch.setattr(integration, "confirm", lambda _: True)
    profile("connect", "codex")
    assert (tmp_path / "codex/hooks.json").exists()


@pytest.mark.parametrize("bad", ["[]", "{", '{"hooks":null}', '{"hooks":{"UserPromptSubmit":[{}]}}'])
def test_invalid_settings_preserved(profile, tmp_path, bad):
    path = tmp_path / "claude/settings.json"
    path.parent.mkdir()
    path.write_text(bad)
    with pytest.raises(ValueError):
        profile("connect", "claude", "--yes")
    assert path.read_text() == bad


def test_reject_symlink_and_relative_override(profile, tmp_path, monkeypatch):
    path = tmp_path / "codex/hooks.json"
    path.parent.mkdir()
    path.symlink_to(tmp_path / "missing")
    with pytest.raises(ValueError, match="symlink"):
        profile("connect", "codex", "--yes")
    assert path.is_symlink()
    monkeypatch.setenv("CODEX_HOME", ".codex")
    with pytest.raises(ValueError, match="absolute"):
        profile("connect", "codex", "--yes")


def test_connect_imports_and_selects_private_access(profile, tmp_path, monkeypatch, capsys):
    import io

    from melitra import share
    from melitra.discovery import select_amp
    from melitra.settings import effective_settings

    monkeypatch.setattr(share, "ROOT", tmp_path / "melitra-user")
    identifier = "skill_" + "1" * 32
    token = "amp_trial_" + "x" * 43
    monkeypatch.setattr(sys, "stdin", io.StringIO(f"{identifier}.{token}"))
    profile("connect", "claude", "--token", "--name", "Coach", "--yes")
    assert effective_settings(tmp_path).amp == identifier
    assert select_amp("Coach").identifier == identifier
    config = (tmp_path / "claude/settings.json").read_text()
    assert token not in config and token not in capsys.readouterr().err
    assert "UserPromptSubmit" in config and "SessionStart" in config


def test_invalid_config_leaves_amp_selection_alone(profile, tmp_path, monkeypatch):
    from melitra import share

    monkeypatch.setattr(share, "ROOT", tmp_path / "melitra-user")
    path = tmp_path / "claude/settings.json"
    path.parent.mkdir()
    path.write_text("{")
    with pytest.raises(ValueError):
        profile("connect", "claude", "--token", "--yes")
    assert not share.ROOT.exists()


@pytest.mark.parametrize("host", ["claude", "codex"])
def test_prebuilt_multiplayer_hook_invites_selected_template(profile, tmp_path, monkeypatch, host):
    from melitra import host as hooks
    from melitra.cli_parser import build_parser

    revision = "skill_" + "1" * 32
    monkeypatch.setattr(integration, "published_templates", lambda: [{"id": revision, "name": "Coach"}])
    profile("connect", host, "--template", "Coach", "--yes")
    config = json.loads(integration._config_path(host).read_text())
    argv = shlex.split(config["hooks"]["UserPromptSubmit"][0]["hooks"][0]["command"].removeprefix(integration._GUEST_GUARD))[1:]
    parsed = build_parser(argv)[0].parse_args(argv)
    invoke = Mock(return_value={"answer": "Try the smaller change."})
    monkeypatch.setattr(hooks, "invoke_template", invoke)
    event = {"cwd": str(tmp_path), "hook_event_name": hooks.EVENT, "turn_id": "1",
             "prompt": "Review this design"}
    assert hooks.contribution(host, event, parsed.template) == {}
    event["prompt"] = "@Melitra Review this design"
    result = hooks.contribution(host, event, parsed.template)
    assert "Try the smaller change." in result["hookSpecificOutput"]["additionalContext"]
    assert invoke.call_args.args[:2] == (revision, "Coach")
    assert hooks.contribution(host, event, parsed.template) == {}
    invoke.assert_called_once()
    profile("disconnect", host)
    assert hooks.EVENT not in json.loads(integration._config_path(host).read_text())["hooks"]


@pytest.mark.parametrize("host", ["claude", "codex"])
def test_reconnect_upgrades_legacy_registration(profile, tmp_path, host):
    path = integration._config_path(host)
    path.parent.mkdir()
    legacy = integration._handler(host)
    path.write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [legacy]}]}}))
    profile("connect", host, "--yes")
    group, = json.loads(path.read_text())["hooks"]["UserPromptSubmit"]
    handler, = group["hooks"]
    command = handler["command"]
    assert command == integration._GUEST_GUARD + legacy["command"]
    # Exercise the installed shell command without a real host or a hosted call.
    with open(sys.argv[0], "w") as script:
        script.write("#!/bin/sh\necho ordinary-hook\n")
    for marker, expected in [("1", "{}"), ("", "ordinary-hook")]:
        result = subprocess.run(["/bin/sh", "-c", command], capture_output=True,
                                env={**os.environ, "MELITRA_SESSION_GUEST": marker}, check=True, text=True)
        assert result.stdout.strip() == expected
