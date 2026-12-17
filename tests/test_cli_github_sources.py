"""Authenticated GitHub evidence, pagination, and pinned local previews."""
from argparse import Namespace

import httpx
import pytest

from melitra import github, github_sources

SHA = "a" * 40
BASE = "b" * 40
TREE = "c" * 40
BLOB = "d" * 40
REPO = "team/app"
ROOT = "/repos/team/app"
PR = ROOT + "/pulls/42"
URL = "https://github.com/team/app/pull/42"
PATCH = "diff --git a/ui/view.py b/ui/view.py\n+new\ndiff --git a/other b/other\n+unrelated"
COMMIT = {"sha": SHA, "author": {"login": "expert"},
          "commit": {"message": "Split the rollout", "tree": {"sha": TREE},
                     "author": {"date": "2026-01-02T00:00:00Z"}}}
PULL = {"head": {"sha": SHA}, "base": {"sha": BASE}, "title": "Rollout",
        "body": "Initial approach", "user": {"login": "creator"}}


def collect(**kwargs):
    options = dict(pr=[], commit=[], repo=None, ref=None, path=[], author=None,
                   since=None, limit=5, discover_only=False)
    return github_sources.collect(Namespace(**(options | kwargs)))


@pytest.fixture
def routes(monkeypatch):
    responses = {
        ROOT: {"visibility": "private", "default_branch": "main"},
        "/user": {"login": "expert"},
        PR: PULL,
        PR + "/commits": [COMMIT],
        PR + "/reviews": [dict(id=1, user={"login": "expert"}, state="CHANGES_REQUESTED", body="Please split")],
        PR + "/comments": [dict(id=2, user={"login": "expert"}, path="ui/view.py", line=7,
                                  diff_hunk="@@ inline", body="Move the update", in_reply_to_id=1)],
        ROOT + "/issues/42/comments": [],
        ROOT + "/commits": [COMMIT],
        ROOT + "/commits/aaaaaaa": COMMIT,
        ROOT + "/git/trees/" + TREE: {"tree": [
            dict(path="AGENTS.md", type="blob", mode="100644", sha=BLOB, size=8),
            dict(path="ui", type="tree", mode="040000", sha=TREE),
            dict(path="symlink", type="blob", mode="120000", sha=BLOB, size=8),
        ]},
        ROOT + "/git/blobs/" + BLOB: httpx.Response(200, text="Do tests"),
        "/search/issues": {"items": [{"number": 42, "updated_at": "2026-01-03T00:00:00Z"}]},
    }
    calls = []

    def handle(request):
        calls.append(request)
        assert request.method == "GET"
        assert request.url.host == "api.github.com" and request.url.scheme == "https"
        assert request.headers["authorization"] == "Bearer private-token"
        if request.headers["accept"] == "application/vnd.github.diff":
            assert request.url.path in (PR, ROOT + "/commits/" + SHA)
            return httpx.Response(200, text=PATCH)
        row = responses[request.url.path]
        if callable(row):
            return row(request)
        return row if isinstance(row, httpx.Response) else httpx.Response(200, json=row)

    real_client = httpx.Client
    monkeypatch.setattr(github, "credentials", lambda: "private-token")
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: real_client(transport=httpx.MockTransport(handle), **kwargs))
    return responses, calls


def test_private_review_authorship_pagination_and_pinned_commit(routes):
    responses, calls = routes

    def discussions(request):
        if request.url.params["page"] == "1":
            return httpx.Response(200, headers={"Link": '<https://untrusted.invalid/>; rel="next"'},
                                  json=[dict(id=3, user={"login": "other"}, body="Unrelated remark")])
        return httpx.Response(200, json=[dict(id=4, user={"login": "Expert"}, body="Second page")])

    responses[ROOT + "/issues/42/comments"] = discussions
    pr, commit = collect(pr=[URL + "?token=hidden#demo"], author="me",
                         commit=["https://github.com/team/app/commit/aaaaaaa"])
    assert pr["visibility"] == "private" and pr["revision"] == SHA and pr["origin"] == URL
    assert all(text in pr["text"] for text in [BASE, "Initial approach", "Please split", "@@ inline",
                                               "line 7", "reply to 1", "Second page", PATCH, "Split the rollout"])
    assert not any(text in str(pr) for text in ["hidden", "Unrelated remark", "private-token"])
    assert commit["origin"].endswith(SHA) and PATCH in commit["text"]
    assert calls[-1].url.path == ROOT + "/commits/" + SHA


def test_pull_movement_rejected(routes):
    responses, _ = routes
    versions = iter([PULL, PULL | {"head": {"sha": BASE}}])
    responses[PR] = lambda request: httpx.Response(200, json=next(versions))
    with pytest.raises(RuntimeError, match="changed"):
        collect(pr=[URL])


@pytest.mark.parametrize("code", [302, 403, 404])
def test_access_denied_and_redirects_never_expose_credentials(routes, code):
    responses, calls = routes
    responses[ROOT] = httpx.Response(code, text="private-token", headers={"Location": "https://other.invalid"})
    with pytest.raises(RuntimeError, match=str(code)) as error:
        collect(pr=[URL])
    assert "private-token" not in str(error.value) and len(calls) == 1


def test_repository_paths_history_and_filters(routes):
    _, calls = routes
    file, commit = collect(repo=REPO, ref="feature/rollout", path=["AGENTS.md", "ui"],
                           author="me", since="2026-01-01", limit=2)
    assert file["revision"] == SHA and file["text"].endswith("Do tests")
    assert "+new" in commit["text"] and "+unrelated" not in commit["text"]
    query = next(call.url.params for call in calls if "path" in call.url.params)
    assert query["path"] == "ui" and query["sha"] == SHA and query["author"] == "expert"
    assert query["since"] == "2026-01-01T00:00:00Z" and query["per_page"] == "2"


def test_metadata_first_bounded_discovery(routes):
    _, calls = routes
    results = collect(repo=REPO, discover_only=True, limit=1, author="me")
    assert len(results) == 1 and results[0]["origin"] == URL
    assert all(call.headers["accept"] == "application/vnd.github+json" for call in calls)
    assert not any(call.url.path.endswith("/comments") for call in calls)
    queries = [call.url.params["q"] for call in calls if call.url.path == "/search/issues"]
    assert all("repo:team/app" in query for query in queries)
    assert {query.split()[-1] for query in queries} == {"author:expert", "reviewed-by:expert", "commenter:expert"}
    calls.clear()
    collect(repo=REPO, path=["AGENTS.md"], discover_only=True)
    assert not any("/blobs/" in call.url.path for call in calls)


@pytest.mark.parametrize("path", ["../key", "symlink", ".env"])
def test_unsafe_paths_rejected_before_blob_access(routes, path):
    _, calls = routes
    with pytest.raises(ValueError):
        collect(repo=REPO, path=[path])
    assert not any("/blobs/" in call.url.path for call in calls)


def test_no_token_for_me_or_invalid_remote(monkeypatch):
    monkeypatch.setattr(github, "credentials", lambda: None)
    with pytest.raises(ValueError, match="Sign in"):
        collect(repo=REPO, author="me")
    with pytest.raises(ValueError, match="GitHub"):
        collect(pr=["https://example.com/team/app/pull/42"])


@pytest.mark.parametrize("counts", [{"commits": 251}, {"changed_files": 3}])
def test_missing_github_evidence_fails_explicitly(routes, counts):
    responses, _ = routes
    responses[PR] = PULL | counts
    with pytest.raises(ValueError, match="250 commits|incomplete"):
        collect(pr=[URL])


def test_template_attaches_linked_issue_and_pr_before_invoke(routes, monkeypatch):
    from melitra import hosted_templates

    responses, calls = routes
    responses[PR] = dict(PULL, state="open", changed_files=1)
    responses[PR + "/files"] = [{"filename": "view.py", "patch": "+new"}]
    responses[ROOT + "/issues/3"] = {"title": "Requirement", "body": "Keep the draft", "state": "open"}
    captured = []
    skill = "skill_" + "a" * 32
    monkeypatch.setattr(hosted_templates, "published_templates", lambda: [{"name": "ChiefTechnicalMulti", "id": skill}])
    monkeypatch.setattr(hosted_templates, "api", lambda path, body, **kw: captured.append(body) or {"answer": "Reviewed"})
    question = f"Does [{URL}]({URL}) address [issue #3](https://github.com/team/app/issues/3)?"
    hosted_templates.command("ChiefTechnicalMulti", question, False)
    assert "Keep the draft" in captured[0]["prompt"]
    assert "view.py\n+new" in captured[0]["prompt"]
    assert sum(call.url.path == PR + "/files" for call in calls) == 1
    responses[ROOT + "/issues/3"] = httpx.Response(404)
    with pytest.raises(ValueError, match="issues/3"):
        hosted_templates.command("ChiefTechnicalMulti", question, False)
    assert len(captured) == 1
