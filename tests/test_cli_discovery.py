"""Local discovery and compatibility with pre-name credentials."""
import io
import json
import sys
import zipfile

import pytest

from melitra import discovery, run, share
from melitra.events import InputRequired

TRIAL = "skill_" + "a" * 32
LIVE = "amp_" + "b" * 32
TRIAL_TOKEN = "amp_trial_" + "x" * 43
LIVE_TOKEN = "amp_live_" + "y" * 43


@pytest.fixture(autouse=True)
def local_access(monkeypatch, tmp_path):
    monkeypatch.setattr(share, "ROOT", tmp_path)


def test_empty_and_legacy_install(tmp_path):
    with pytest.raises(InputRequired, match="melitra use access"):
        discovery.select_amp()
    directory = tmp_path / "access"
    directory.mkdir()
    (directory / TRIAL).write_text(TRIAL_TOKEN)
    (directory / "temp").write_text("incomplete")
    assert discovery.select_amp().label == TRIAL
    entries = [{"id": TRIAL, "name": TRIAL}]
    assert run("list") == {"multis": [dict(entries[0], revision_id=TRIAL)], "amps": entries}
    assert run("use", "list") == {"ids": [TRIAL]}
    with pytest.raises(ValueError, match="Unknown Multi"):
        discovery.select_amp("missing")


@pytest.mark.parametrize("display,expected", [("ChiefTechnicalMulti", "ChiefTechnicalMulti"), ("unsafe\x1b[1m", TRIAL)])
def test_plugin_name(tmp_path, display, expected):
    path = tmp_path / "amp.zip"
    with zipfile.ZipFile(path, "w") as package:
        package.writestr("amp/plugin/.plugin-access", TRIAL_TOKEN)
        package.writestr("amp/plugin/scripts/invoke.py", f"https://api.melitra.com/v1/builder/trial-amps/{TRIAL}/invoke")
        package.writestr("amp/plugin/.codex-plugin/plugin.json", json.dumps({"interface": {"displayName": display}}))
    assert run("use", "access", plugin=path) == {"id": TRIAL}
    assert discovery.select_amp(expected.lower()).name == expected
    assert (tmp_path / "access" / TRIAL).read_text() == TRIAL_TOKEN
    assert run("use", "forget", TRIAL) == {"removed": TRIAL}
    assert not (tmp_path / "amp-names" / TRIAL).exists()
    assert run("list") == {"multis": [], "amps": []}


def test_name_from_token_install_and_ambiguous_selection(monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO(f"{TRIAL}.{TRIAL_TOKEN}"))
    run("use", "access", amp_name="ChiefTechnicalMulti")
    share.access(LIVE, LIVE_TOKEN, name="chieftechnicalmulti")
    for selector in (None, "ChiefTechnicalMulti"):
        with pytest.raises(InputRequired, match="--multi ID"):
            discovery.select_amp(selector)
    assert discovery.select_amp(TRIAL).identifier == TRIAL
    choices = iter(["0", "2"])
    monkeypatch.setattr(discovery, "prompt", lambda _: next(choices))
    assert discovery.select_amp(interactive=True).identifier == TRIAL
    assert TRIAL_TOKEN not in capsys.readouterr().err


def test_failed_replacement_keeps_existing_name(monkeypatch):
    share.access(TRIAL, TRIAL_TOKEN, name="Original")
    monkeypatch.setattr(share, "confirm", lambda _: False)
    share.access(TRIAL, "amp_trial_" + "z" * 43, name="New")
    assert discovery.select_amp().name == "Original"
    with pytest.raises(ValueError):
        share.access(TRIAL, TRIAL_TOKEN, name=TRIAL_TOKEN)


def test_invalid_response_is_not_a_completed_turn(monkeypatch):
    share.access(TRIAL, TRIAL_TOKEN)
    monkeypatch.setattr(share, "request", lambda *args, **kwargs: {"response": " "})
    events = []
    with pytest.raises(RuntimeError, match="invalid response"):
        run("use", "request", TRIAL, prompt="hello", on_event=events.append)
    assert "request_completed" not in [event["event"] for event in events]


@pytest.mark.parametrize("spelling", ["list", "--list"])
def test_signed_in_cli_discovers_and_asks_global_templates(monkeypatch, capsys, spelling, tmp_path):
    from melitra import cli, hosted_templates

    names = ["ChiefTechnicalMulti", "StayHumanMulti", "FounderMulti", "WebDevMulti"]
    rows = [{"name": name, "kind": "template", "published": True, "available": True,
             "id": "skill_" + str(i) * 32} for i, name in enumerate(names, 1)]
    custom = "Genius Researcher · 7cb7168b"
    names.append(custom)
    rows.append({"name": custom, "kind": "owned", "available": True, "id": "skill_" + "a" * 24 + "7cb7168b"})
    calls = []

    def api(path, body=None, **kwargs):
        if body is None:
            assert path == "/companion-amps"
            return {"amps": rows + [dict(rows[0], published=False, name="Withdrawn"), dict(rows[-1], available=False, name="Unavailable")]}
        calls.append((path, body))
        return {"answer": "Reviewed"}

    monkeypatch.setattr(hosted_templates.client, "builder_grant", lambda root: {})
    monkeypatch.setattr(hosted_templates, "api", api)
    monkeypatch.setattr(cli, "free_account", lambda: False)
    monkeypatch.setattr(sys, "argv", ["melitra", spelling, "--json"])
    cli.main()
    assert [r["name"] for r in json.loads(capsys.readouterr().out)["multis"]] == names
    monkeypatch.setattr(sys, "argv", ["melitra", spelling])
    cli.main()
    assert f"{custom} · your custom Multi · your credits" in capsys.readouterr().out
    asset = tmp_path / "logo.png"
    asset.write_bytes(b"\x89PNG\r\n\x1a\n")
    for row in rows:
        monkeypatch.setattr(sys, "argv", ["melitra", "templates", row["name"], "My question",
                                          "--file", str(asset), "--website", "https://example.org/design"])
        cli.main()
        assert capsys.readouterr().out.strip() == "Reviewed"
        assert calls[-1][1]["attachment"] == {"format": "png", "data": "iVBORw0KGgo="}
        assert calls[-1][1]["website_url"] == "https://example.org/design"
        assert calls[-1][0] == f"/companion-amps/{row['id']}/invoke"
        assert calls[-1][1]["published_template_only"] is (row["kind"] == "template")
    assert len(calls) == len(rows)
