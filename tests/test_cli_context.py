"""Explicit ask sources and zero-credit previews."""
import argparse
import io
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest

from melitra import cli, context, github, share
from melitra.response_style import MAX_PROMPT_CHARS, style_prompt


@pytest.fixture
def prepare(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(share, "request", Mock(side_effect=AssertionError("unexpected hosted call")))
    parser = argparse.ArgumentParser()
    parser.add_argument("prompt", nargs="?")
    parser.add_argument("--stdin", action="store_true", dest="read_stdin")
    parser.add_argument("--resume")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--events", action="store_true")
    context.register_context(parser)

    def invoke(*args):
        options = parser.parse_args(args)
        previewed = context.prepare_context(options)
        assert not {"pr", "commit", "diff", "file", "preview_only"} & vars(options).keys()
        return previewed, options.prompt

    return invoke


@pytest.mark.parametrize("flag,change,endpoint", [
    ("--pr", "pull/42", "pulls/42"),
    ("--commit", "commit/abc1234", "commits/abc1234"),
])
def test_github_change_with_files_and_exact_preview(prepare, monkeypatch, capsys, flag, change, endpoint):
    Path("AGENTS.md").write_text("project rules")
    Path("app.py").write_text("print(42)")
    args = ["Review", flag, f"https://github.com/team/app/{change}?private=query",
            "--file", "AGENTS.md", "--file", "app.py", "--json"]
    monkeypatch.setattr(github, "credentials", lambda: "test-credential")

    def fetch(request):
        assert str(request.url) == f"https://api.github.com/repos/team/app/{endpoint}"
        return httpx.Response(200, text="diff --git a/app b/app\n+change")

    with httpx.Client(transport=httpx.MockTransport(fetch)) as transport:
        monkeypatch.setattr(github.httpx, "stream", transport.stream)
        assert prepare(*args, "--preview-only")[0]
        result = json.loads(capsys.readouterr().out)
        previewed, prompt = prepare(*args)
    assert not previewed
    assert result == {"prompt": style_prompt(prompt), "cost": 0}
    assert all(term in prompt for term in ["+change", "project rules", "print(42)"])
    assert "test-credential" not in prompt and "private=query" not in prompt


def test_local_diff_staged_unstaged_and_unborn_branch(prepare):
    def git(*args):
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
                        "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args],
                       capture_output=True, check=True)

    git("init")
    Path("tracked").write_text("initial\n")
    git("add", "tracked")
    assert "+initial" in prepare("review", "--diff")[1]
    git("commit", "-m", "fixture")
    with pytest.raises(ValueError, match="No tracked changes"):
        prepare("review", "--diff")
    Path("tracked").write_text("modified\n")
    Path("staged").write_text("new file\n")
    git("add", "staged")
    Path("private").write_text("untracked\n")
    _, prompt = prepare("review", "--diff")
    assert "+new file" in prompt and "+modified" in prompt and "untracked" not in prompt


@pytest.mark.parametrize("content", [b"", b"\x00", b"\xff", b"x" * MAX_PROMPT_CHARS])
def test_invalid_files_are_never_truncated_or_sent(prepare, content):
    Path("bad").write_bytes(content)
    with pytest.raises(ValueError):
        prepare("review", "--file", "bad")


def test_validate_sources_before_reading(prepare):
    with pytest.raises(ValueError, match="--resume"):
        prepare("review", "--resume", "abc", "--file", "missing")
    with pytest.raises(ValueError, match="piped"):
        prepare("review", "--stdin", "--file", "missing")
    with pytest.raises(ValueError, match="question"):
        prepare("--file", "missing")
    with pytest.raises(SystemExit):
        prepare("review", "--pr", "url", "--diff")


def test_preview_stdin(prepare, monkeypatch, capsys):
    monkeypatch.setattr(sys, "stdin", io.StringIO("explicit text"))
    assert prepare("--preview-only", "--json")[0]
    assert json.loads(capsys.readouterr().out)["prompt"] == style_prompt("explicit text")


def test_cli_preview_events_and_file_request(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(share, "ROOT", tmp_path / "profile")
    monkeypatch.setattr(sys, "stdin", io.StringIO())
    request = Mock(return_value={"response": "Looks good."})
    monkeypatch.setattr(share, "request", request)
    monkeypatch.setattr(sys, "argv", ["melitra", "ask", "Review", "--preview-only", "--events"])
    cli.main()
    result = capsys.readouterr()
    assert [json.loads(line)["event"] for line in result.err.splitlines()] == ["started", "completed"]
    request.assert_not_called()

    share.access("skill_" + "a" * 32, "amp_trial_" + "x" * 43)
    path = tmp_path / "flow.py"
    path.write_text("print(42)")
    monkeypatch.setattr(sys, "argv", ["melitra", "ask", "Review", "--file", str(path), "--json"])
    cli.main()
    assert json.loads(capsys.readouterr().out)["response"] == "Looks good."
    request.assert_called_once()
    assert "print(42)\n\n[Melitra response guide" in request.call_args.args[1]["prompt"]


def test_website_preview_and_template_use_share_explicit_field(prepare, monkeypatch, capsys):
    from melitra import hosted_templates

    site = "https://example.org/plans"
    assert prepare("Which one?", "--website", site, "--json", "--preview-only")[0]
    preview = json.loads(capsys.readouterr().out)
    assert preview["website_url"] == site and preview["cost"] == 0
    send = Mock(return_value={"answer": "Reviewed"})
    monkeypatch.setattr(hosted_templates, "api", send)
    monkeypatch.setattr(hosted_templates, "hosted_multis", lambda: [{"id": "skill_" + "a"*32, "name": "WebDevMulti"}])
    monkeypatch.setattr(sys, "argv", ["melitra", "templates", "WebDevMulti", "--website", site, "give me feedback on melitra.com", "--json"])
    cli.main()
    assert send.call_args.args[1]["website_url"] == site
    assert send.call_args.args[1]["published_template_only"]


def test_binary_preview_and_request(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(share, "ROOT", tmp_path / "profile")
    request = Mock(return_value={"response": "Looks good."})
    monkeypatch.setattr(share, "request", request)
    share.access("skill_" + "a" * 32, "amp_trial_" + "x" * 43)
    file = tmp_path / "report.pdf"
    file.write_bytes(b"%PDF-1.5")
    args = ["melitra", "ask", "Review", "--file", str(file), "--json"]
    monkeypatch.setattr(sys, "argv", [*args, "--preview-only"])
    cli.main()
    preview = json.loads(capsys.readouterr().out)
    assert "report.pdf" in preview["prompt"] and preview["cost"] == 0
    request.assert_not_called()
    monkeypatch.setattr(sys, "argv", args)
    cli.main()
    payload = request.call_args.args[1]
    assert payload["attachment"] == {"format": "pdf", "data": "JVBERi0xLjU="}
    assert payload["prompt"] == preview["prompt"]
