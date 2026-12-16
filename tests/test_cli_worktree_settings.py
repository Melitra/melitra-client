"""Project preferences cover every linked worktree of the repository."""
import io
import json
import subprocess
import sys
from unittest.mock import Mock

import pytest

from melitra import cli, settings, share

AMP = "skill_" + "1" * 32


def _git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setattr(share, "ROOT", tmp_path / "user")
    root = tmp_path / "repo"
    root.mkdir()
    _git("init", "-q", cwd=root)
    _git("-c", "user.email=dev@example.com", "-c", "user.name=Dev",
         "commit", "-q", "--allow-empty", "-m", "init", cwd=root)
    monkeypatch.chdir(root)
    return root


@pytest.mark.parametrize("location", ["inside", "outside"])
def test_project_opt_out_applies_to_linked_worktrees(repo, tmp_path, monkeypatch, capsys, location):
    # Claude Code places worktrees under the repository; Codex keeps them elsewhere.
    worktree = repo / ".claude/worktrees/feature" if location == "inside" else tmp_path / "wt"
    _git("worktree", "add", "-q", str(worktree), cwd=repo)
    share.access(AMP, "amp_trial_" + "x" * 43, name="Coach")
    request = Mock(return_value={"response": "advice"})
    monkeypatch.setattr(share, "request", request)

    def run(*args, payload=None):
        monkeypatch.setattr(sys, "argv", ["melitra", *args])
        monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(json.dumps(payload).encode())))
        cli.main()
        return capsys.readouterr().out

    run("settings", "participation", "off", "--project")
    assert settings.project_root(worktree) == repo
    event = {"hook_event_name": "UserPromptSubmit", "permission_mode": "default",
             "prompt": "Review this migration plan", "session_id": "session", "cwd": str(worktree)}
    assert json.loads(run("hook", "claude", payload=event)) == {}
    request.assert_not_called()


def test_submodules_and_plain_gitfiles_keep_their_own_root(tmp_path):
    checkout = tmp_path / "vendored"
    checkout.mkdir()
    (checkout / ".git").write_text("gitdir: ../.git/modules/vendored\n")
    assert settings.project_root(checkout) == checkout
