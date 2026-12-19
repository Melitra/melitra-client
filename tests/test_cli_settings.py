"""Global and project preferences are owned by the local user."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from melitra import settings, share

IDENTIFIER = "skill_" + "a" * 32


@pytest.fixture
def command(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(share, "ROOT", tmp_path / "profile")
    project = tmp_path / "workspace"
    project.mkdir()
    monkeypatch.chdir(project)
    parser = argparse.ArgumentParser()
    settings.register_settings(parser.add_subparsers())

    def invoke(*args):
        settings.settings_command(parser.parse_args(["settings", *args]))
        return capsys.readouterr().out

    return invoke


def install():
    share.access(IDENTIFIER, "amp_trial_" + "x" * 43, name="ChiefTechnicalMulti")


def test_project_overrides_inherit_per_key_and_reset(command, tmp_path, monkeypatch):
    root = Path.cwd()
    (root / ".git").write_text("gitdir: /unused")
    nested = root / "src"
    nested.mkdir()
    (root / ".melitra").mkdir()
    (root / ".melitra/settings.json").write_text('{"participation":"off"}')
    assert "always (default)" in command()
    assert not share.ROOT.exists()
    install()
    command("participation", "manual", "--amp", "chieftechnicalmulti")
    monkeypatch.chdir(nested)
    assert settings.project_root(nested) == root
    output = command("participation", "off", "--project")
    assert "off (project)" in output and "ChiefTechnicalMulti (global)" in output
    assert settings.effective_settings(tmp_path).participation == "manual"
    assert settings.effective_settings(root).amp == IDENTIFIER
    assert "manual (global)" in command("reset", "--project")
    assert "always (default)" in command("reset")
    assert settings.effective_settings(root).amp is None
    assert not list(nested.iterdir())


def test_scope_without_git_and_nested_repository(command):
    root = Path.cwd()
    child = root / "nested"
    child.mkdir()
    command("participation", "off", "--project")
    assert settings.effective_settings(child).participation == "always"
    (root / ".git").mkdir()
    assert settings.effective_settings(child).participation == "off"
    (child / ".git").mkdir()
    assert settings.effective_settings(child).participation == "always"


@pytest.mark.parametrize("raw", ["{", "null", "{}", '{"amp":"fake"}', '{"participation":"bad"}'])
def test_corrupt_preferences_fail_closed_until_reset(command, raw):
    command("participation", "off")
    path = share.ROOT / "settings/global.json"
    path.write_text(raw)
    with pytest.raises(ValueError, match="settings reset"):
        settings.effective_settings(Path.cwd())
    with pytest.raises(ValueError, match="settings reset"):
        command("participation", "always")
    assert path.read_text() == raw
    assert "always (default)" in command("reset")


def test_invalid_update_is_not_partially_saved(command):
    install()
    command("participation", "off")
    with pytest.raises(ValueError, match="Unknown Multi"):
        command("participation", "always", "--amp", "missing")
    assert settings.effective_settings(Path.cwd()).participation == "off"
    with pytest.raises(ValueError):
        command("reset", "off")


def test_concurrent_updates_preserve_distinct_fields(command):
    install()
    parser = argparse.ArgumentParser()
    settings.register_settings(parser.add_subparsers())
    changes = [parser.parse_args(["settings", "participation", "manual"]),
               parser.parse_args(["settings", "amp", "ChiefTechnicalMulti"])]
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(settings.settings_command, changes))
    result = settings.effective_settings(Path.cwd())
    assert (result.participation, result.amp) == ("manual", IDENTIFIER)


def test_device_diagnostics_opt_out_survives_project_and_preference_resets(command):
    assert "CLI diagnostics  on" in command()
    assert "CLI diagnostics  off" in command("diagnostics", "off")
    assert "CLI diagnostics  off" in command("reset")
    assert "CLI diagnostics  off" in command("reset", "--project")
    with pytest.raises(ValueError, match="this device"):
        command("diagnostics", "on", "--project")
    assert "CLI diagnostics  on" in command("diagnostics", "on")
