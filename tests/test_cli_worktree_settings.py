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

    settings_output = run("settings", "participation", "off", "--project")  # Read before the hook call.
    assert "Updated project settings." in settings_output
    assert settings.project_root(worktree) == repo
    event = {"hook_event_name": "UserPromptSubmit", "permission_mode": "default",
             "prompt": "Review this migration plan", "session_id": "session", "cwd": str(worktree)}
    assert json.loads(run("hook", "claude", payload=event)) == {}
    request.assert_not_called()


@pytest.mark.parametrize("gitfile", [
    "gitdir: ../.git/modules/vendored\n",  # submodule: gitdir without commondir
    "gitdir: ../missing/worktrees/vendored\n",  # dangling gitdir
    "gitdir: ../../../../../../../../etc/passwd\n",  # traversal to a regular file
    "gitdir: ../other\n",  # commondir that does not name a .git directory
    "not a gitfile\n",
    b"gitdir: \xff\xfe\n",
])
def test_unusual_gitfiles_keep_their_own_root(tmp_path, gitfile):
    checkout = tmp_path / "vendored"
    checkout.mkdir()
    other = tmp_path / "other"
    (other / "elsewhere").mkdir(parents=True)
    (other / "commondir").write_text("elsewhere\n")
    marker = checkout / ".git"
    marker.write_bytes(gitfile) if isinstance(gitfile, bytes) else marker.write_text(gitfile)
    assert settings.project_root(checkout) == checkout


def test_repository_reached_through_a_symlink(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    (tmp_path / "alias").symlink_to(real, target_is_directory=True)
    repo = tmp_path / "alias" / "repo"
    repo.mkdir()
    _git("init", "-q", cwd=repo)
    _git("-c", "user.email=dev@example.com", "-c", "user.name=Dev",
         "commit", "-q", "--allow-empty", "-m", "init", cwd=repo)
    _git("worktree", "add", "-q", str(repo / "wt"), cwd=repo)
    assert settings.project_root(repo / "wt") == settings.project_root(repo) == real / "repo"


def test_symlinked_git_directory_falls_back_like_git(tmp_path):
    # When .git is a symlink (or Windows junction) to a directory with another name,
    # Git itself reports that directory as the main worktree, so the main checkout
    # cannot be recovered. The worktree keeps its own settings scope.
    repo = tmp_path / "repo"
    repo.mkdir()
    _git("init", "-q", cwd=repo)
    _git("-c", "user.email=dev@example.com", "-c", "user.name=Dev",
         "commit", "-q", "--allow-empty", "-m", "init", cwd=repo)
    storage = tmp_path / "storage"
    (repo / ".git").rename(storage)
    (repo / ".git").symlink_to(storage, target_is_directory=True)
    worktree = tmp_path / "wt"
    _git("worktree", "add", "-q", str(worktree), cwd=repo)
    assert settings.project_root(worktree) == worktree
