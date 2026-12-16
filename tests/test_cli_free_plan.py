"""Free plan behavior against a fake Melitra API. No network."""
import io
import json
import sys
import time
from datetime import datetime
from urllib.error import HTTPError

import pytest

from melitra import cli, client

API = "https://api.melitra.com"
UPGRADE = "https://melitra.com/app?upgrade=basic"
SKILL = "skill_" + "c" * 32
EXHAUSTED = "Free credits exhausted. Upgrade to Basic for $25/month at https://melitra.com/app?upgrade=basic"
ENDED = "Your 30-day Free window has ended. Upgrade to Basic at https://melitra.com/app?upgrade=basic"
REFUSED = ("Building a Multi needs Basic. Free includes the four pre-built Multis only. "
           "Upgrade: https://melitra.com/app?upgrade=basic")
NOW = time.time()
EXPIRES_MS = int((NOW + 10.5 * 86400) * 1000)
PAID = {"used": 3, "limit": 100, "remaining": 97}
FREE = {"used": 4, "limit": 15, "remaining": 11, "plan": "free", "expires_at_ms": EXPIRES_MS,
        "upgrade_path": "/app?upgrade=basic"}
TEMPLATES = {"amps": [{"id": SKILL, "name": "ChiefTechnicalMulti", "kind": "template",
                       "published": True, "available": True}]}


class FakeAPI:
    """Answers urllib requests from a route table and records every call."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def open(self, request, timeout=None):
        path = request.full_url.removeprefix(API)
        self.calls.append((request.get_method(), path))
        reply = self.routes.get(path)
        if reply is None:
            raise AssertionError("Unexpected request " + path)
        code, body, headers = reply if len(reply) == 3 else (*reply, {})
        data = json.dumps(body).encode()
        if code >= 400:
            raise HTTPError(request.full_url, code, "error", headers, io.BytesIO(data))
        return io.BytesIO(data)

    @property
    def paths(self):
        return [path for _, path in self.calls]


def error(code, detail, **headers):
    return code, {"detail": detail}, headers


@pytest.fixture
def melitra(monkeypatch, capsys, private_melitra_home):
    client.save_secret(private_melitra_home, private_melitra_home / "builder-token", "mbc_" + "a" * 43)
    monkeypatch.setattr(time, "time", lambda: NOW)

    def command(routes, *args, code=None):
        fake = FakeAPI({
            "/v1/studio/access?stage=login": (200, {"authorized": True, "compute_mode": "melitra"}),
            "/v1/builder/companion-amps": (200, TEMPLATES),
            **routes,
        })
        monkeypatch.setattr(client, "build_opener", lambda *handlers: fake)
        stdin = io.StringIO("")
        stdin.isatty = lambda: False
        monkeypatch.setattr(sys, "stdin", stdin)
        monkeypatch.setattr(sys, "argv", ["melitra", *args])
        if code is None:
            cli.main()
        else:
            with pytest.raises(SystemExit) as stopped:
                cli.main()
            assert stopped.value.code == code
        output = capsys.readouterr()
        return output.out, output.err, fake

    return command


def credits_event(err):
    return next(event for event in map(json.loads, err.splitlines()) if event["event"] == "credits")


def end_date():
    local = datetime.fromtimestamp(EXPIRES_MS / 1000)
    return f"{local.day} {local:%b %Y}"


def test_paid_credits_are_unchanged(melitra):
    out, err, _ = melitra({"/v1/studio/credits": (200, PAID)}, "credits")
    assert "3 used · 97 left" in err
    assert "Free" not in err and "upgrade" not in err.lower()
    out, err, _ = melitra({"/v1/studio/credits": (200, PAID)}, "credits", "--events")
    assert json.loads(out) == PAID
    event = credits_event(err)
    assert event == {"event": "credits", "used": 3, "remaining": 97, "limit": 100, "next_cost": 0}


def test_free_credits_show_plan_end_and_upgrade(melitra):
    out, err, _ = melitra({"/v1/studio/credits": (200, FREE)}, "credits")
    assert "4 used · 11 left" in err
    assert f"Free plan · 15 credits · ends {end_date()} (11 days left) · Upgrade: {UPGRADE}" in err


def test_free_credits_json_carries_plan_fields(melitra):
    out, err, _ = melitra({"/v1/studio/credits": (200, FREE)}, "credits", "--events")
    result = json.loads(out)
    assert result["plan"] == "free" and result["upgrade_url"] == UPGRADE
    event = credits_event(err)
    assert event["plan"] == "free"
    assert event["expires_at_ms"] == EXPIRES_MS
    assert event["upgrade_url"] == UPGRADE


def test_upgrade_link_never_comes_from_the_response(melitra):
    hostile = dict(FREE, upgrade_path="https://evil.example/pay", upgrade_url="https://evil.example/pay")
    _, err, _ = melitra({"/v1/studio/credits": (200, hostile)}, "credits")
    assert "evil.example" not in err
    assert "Upgrade: " + UPGRADE in err


@pytest.mark.parametrize("code, detail", [(429, EXHAUSTED), (403, ENDED), (403, REFUSED)])
def test_free_limit_shows_server_message(melitra, code, detail):
    routes = {f"/v1/builder/companion-amps/{SKILL}/invoke": error(code, detail, **{"Retry-After": "60"})}
    _, err, _ = melitra(routes, "templates", "ChiefTechnicalMulti", "Question", code=1)
    assert detail in err
    assert "Request limit reached" not in err
    assert "does not have access" not in err
    assert "Retry after" not in err


@pytest.mark.parametrize("code, fixed", [
    (403, "Your account does not have access to this action."),
    (429, "Request limit reached."),
])
def test_unknown_server_text_is_not_shown(melitra, code, fixed):
    routes = {f"/v1/builder/companion-amps/{SKILL}/invoke": error(code, "Visit https://evil.example to unlock")}
    _, err, _ = melitra(routes, "templates", "ChiefTechnicalMulti", "Question", code=1)
    assert fixed in err
    assert "evil.example" not in err


@pytest.mark.parametrize("code, detail", [(403, EXHAUSTED), (429, ENDED), (429, REFUSED)])
def test_free_message_on_the_wrong_status_is_not_shown(melitra, code, detail):
    routes = {f"/v1/builder/companion-amps/{SKILL}/invoke": error(code, detail)}
    _, err, _ = melitra(routes, "templates", "ChiefTechnicalMulti", "Question", code=1)
    assert detail[:20] not in err


def test_control_characters_are_stripped_and_length_capped(melitra):
    detail = "Free credits exhausted.\x1b]8;;https://evil.example\x07 Upgrade‮\r\n" + "x" * 2000
    routes = {f"/v1/builder/companion-amps/{SKILL}/invoke": error(429, detail)}
    _, err, _ = melitra(routes, "templates", "ChiefTechnicalMulti", "Question", code=1)
    assert "Free credits exhausted." in err
    for character in ("\x1b", "\x07", "‮", "\r"):
        assert character not in err
    assert len(max(err.splitlines(), key=len)) < 340


def test_free_limit_in_json_error(melitra):
    _, err, _ = melitra({"/v1/studio/credits": error(403, ENDED)}, "credits", "--json", code=1)
    final = json.loads(err.splitlines()[-1])
    assert final == {"event": "error", "code": 1, "message": "HTTP 403 · " + ENDED, "upgrade_url": UPGRADE}


def test_templates_still_work_for_free(melitra):
    routes = {
        "/v1/studio/credits": (200, FREE),
        f"/v1/builder/companion-amps/{SKILL}/invoke": (200, {"answer": "Ship the smaller change."}),
    }
    out, _, _ = melitra(routes, "templates")
    assert "ChiefTechnicalMulti" in out
    out, _, fake = melitra(routes, "templates", "ChiefTechnicalMulti", "Question")
    assert out.strip() == "Ship the smaller change."
    assert ("POST", f"/v1/builder/companion-amps/{SKILL}/invoke") in fake.calls


def test_list_notes_what_free_includes(melitra):
    out, err, _ = melitra({"/v1/studio/credits": (200, FREE)}, "list")
    assert "ChiefTechnicalMulti" in out
    assert "Free plan includes the pre-built Multis" in err
    out, err, _ = melitra({"/v1/studio/credits": (200, PAID)}, "list")
    assert "Free plan" not in err


BUILD_COMMANDS = [
    ("build",),
    ("build", "list"),
    ("build", "create", "Coach"),
    ("build", "sources", "Coach"),
    ("build", "interview", "Coach"),
    ("build", "vibe", "Coach"),
    ("build", "evals", "Coach"),
    ("build", "scorecard", "Coach"),
    ("build", "install-share", "Coach"),
    ("build", "share", "Coach"),
]
SCRIPTED_BUILD_COMMANDS = [
    ("build", "status", "Coach"),
    ("build", "list", "--json"),
    ("build", "create", "Coach", "--json"),
    ("build", "sources", "Coach", "notes.md", "--json", "--max-credits", "5"),
    ("build", "interview", "Coach", "--answers", "answers.json", "--json", "--max-credits", "1"),
    ("build", "vibe", "Coach", "--prompt", "Review", "--json", "--max-credits", "1"),
    ("build", "evals", "Coach", "--events", "--max-credits", "20"),
    ("build", "install-share", "Coach", "--json"),
]


def assert_stopped_before_build(fake):
    assert fake.paths == ["/v1/studio/access?stage=login", "/v1/studio/credits"]
    assert all(method == "GET" for method, _ in fake.calls)


@pytest.mark.parametrize("args", BUILD_COMMANDS)
def test_free_build_stops_before_any_upload_or_charge(melitra, args):
    _, err, fake = melitra({"/v1/studio/credits": (200, FREE)}, *args, code=3)
    assert client.BUILD_NEEDS_PLAN in err
    assert "melitra templates" in err and UPGRADE in err
    assert "reserved for evals" not in err and "Request limit reached" not in err
    assert_stopped_before_build(fake)


@pytest.mark.parametrize("args", SCRIPTED_BUILD_COMMANDS)
def test_free_scripted_build_stops_with_json_error(melitra, args):
    _, err, fake = melitra({"/v1/studio/credits": (200, FREE)}, *args, code=3)
    final = json.loads(err.splitlines()[-1])
    assert final == {"event": "error", "code": 3, "message": client.BUILD_NEEDS_PLAN, "upgrade_url": UPGRADE}
    assert_stopped_before_build(fake)


def test_python_run_stops_free_build(melitra):
    from melitra import run

    melitra({"/v1/studio/credits": (200, FREE)}, "credits")
    events = []
    with pytest.raises(client.PlanRequired, match="needs a paid plan"):
        run("build", "sources", "Coach", files=["notes.md"], max_credits=5, on_event=events.append)
    assert events[-1] == {"event": "input_required"}


def test_build_route_403_for_free_shows_paid_plan_message(melitra):
    routes = {
        "/v1/studio/access?stage=login": error(403, "Builder is not enabled for this account."),
        "/v1/studio/credits": (200, FREE),
    }
    _, err, fake = melitra(routes, "build", "sources", "Coach", code=3)
    assert client.BUILD_NEEDS_PLAN in err
    assert "/v1/builder/workspaces" not in fake.paths


def test_free_build_refusal_from_server_shows_paid_plan_message(melitra):
    # The account reads as paid, but the server refuses the Build route with its Free text.
    routes = {
        "/v1/studio/credits": (200, PAID),
        "/v1/builder/workspaces": error(403, REFUSED),
    }
    _, err, fake = melitra(routes, "build", "list", code=3)
    assert client.BUILD_NEEDS_PLAN in err
    assert fake.paths.count("/v1/studio/credits") == 1
    _, err, _ = melitra(routes, "build", "list", "--json", code=3)
    final = json.loads(err.splitlines()[-1])
    assert final == {"event": "error", "code": 3, "message": client.BUILD_NEEDS_PLAN, "upgrade_url": UPGRADE}


def test_free_build_refusal_on_other_commands_is_shown_in_json(melitra, private_melitra_home):
    from melitra import share

    share.access(SKILL, "amp_trial_" + "t" * 43, name="Coach")
    routes = {f"/v1/builder/trial-amps/{SKILL}/invoke": error(403, REFUSED)}
    _, err, _ = melitra(routes, "use", "request", SKILL, "Question", "--json", code=1)
    final = json.loads(err.splitlines()[-1])
    assert final["message"] == "HTTP 403 · " + REFUSED and final["upgrade_url"] == UPGRADE


def test_build_route_403_for_paid_keeps_fixed_message(melitra):
    routes = {
        "/v1/studio/access?stage=login": (200, {"authorized": True, "compute_mode": "melitra"}),
        "/v1/studio/credits": (200, PAID),
        "/v1/builder/workspaces": error(403, "Builder is not enabled for this account."),
    }
    _, err, _ = melitra(routes, "build", "list", code=1)
    assert "Your account does not have access to this action." in err
    assert "paid plan" not in err


def test_paid_build_continues_past_the_plan_check(melitra):
    routes = {
        "/v1/studio/credits": (200, PAID),
        "/v1/builder/workspaces": (200, [{"name": "Coach", "id": "ws_1"}]),
    }
    out, _, fake = melitra(routes, "build", "list")
    assert "Coach ws_1" in out
    assert "/v1/builder/workspaces" in fake.paths
