"""Public Python SDK contracts using synthetic HTTP responses."""
import time

import httpx
import melitra as sdk
import pytest
from melitra import Amp, MelitraError


def test_registry_pin_roundtrip_and_invalid_responses_preserve_history(monkeypatch):
    calls = []
    outputs = [{'response':'First', 'request_id':'r1', 'model':'test','configuration_version':'v1','conversation_id':'c1','release_id':'release1'}, {}, {'response':'Next', 'request_id':'r2','model':'test','configuration_version':'v1','conversation_id':'c1'}]
    def handle(req):
        import json
        calls.append(json.loads(req.content))
        return httpx.Response(200, json=outputs.pop(0))
    real_client = httpx.Client
    monkeypatch.setattr(httpx, 'Client', lambda **kw: real_client(**kw, transport=httpx.MockTransport(handle)))
    monkeypatch.setenv('MELITRA_API_KEY','test-key')
    with Amp('practice') as amp:
        assert amp.ask('Hello').conversation_id == 'c1'
        with pytest.raises(MelitraError, match='invalid response'):
            amp.ask('Malformed')
        amp.ask('Again')
        assert calls[-1]['conversation_id'] == 'c1'
        assert calls[-1]['variant'] == 'multi'
        assert [m['content'] for m in calls[-1]['messages'][:-1]] == ['Hello','First']
        assert calls[-1]['messages'][-1]['content'].startswith('Again\n\n[Melitra response guide')
        amp._lock.acquire()
        try:
            with pytest.raises(MelitraError, match='Wait'):
                amp.ask('Concurrent')
        finally:
            amp._lock.release()


@pytest.mark.parametrize('url', ['http://example.com', 'https://example.com/path', 'https://user:secret@example.com', 'https://example.com?key=x'])
def test_reject_unsafe_key_destinations(url):
    with pytest.raises(ValueError, match='HTTPS'):
        Amp('practice', api_key='test', base_url=url)


def test_timeout_and_redirect_are_not_retried(monkeypatch):
    calls = []
    def handle(req):
        calls.append(req)
        if len(calls) == 1:
            raise httpx.ReadTimeout('secret', request=req)
        return httpx.Response(307, headers={'Location':'https://other.example'})
    real_client = httpx.Client
    monkeypatch.setattr(httpx, 'Client', lambda **kw: real_client(**kw, transport=httpx.MockTransport(handle)))
    with Amp('practice', api_key='test') as amp:
        with pytest.raises(MelitraError, match='no automatic retry'):
            amp.ask('Hello')
        with pytest.raises(MelitraError) as error:
            amp.ask('Hello')
        assert error.value.status_code == 307
        assert amp._messages == []
    assert len(calls) == 2


def test_vanilla_is_explicit_one_shot_and_rejects_invalid_variant_before_http(monkeypatch):
    import json
    calls = []
    real_client = httpx.Client
    def handle(req):
        calls.append(json.loads(req.content))
        return httpx.Response(200, json={'response': 'Answer', 'request_id': f'r{len(calls)}', 'model': 'test', 'configuration_version': 'v1', 'conversation_id': f'c{len(calls)}'})
    monkeypatch.setattr(httpx, 'Client', lambda **kw: real_client(**kw, transport=httpx.MockTransport(handle)))
    for variant in ('invalid', '', None):
        with pytest.raises(ValueError, match='variant'):
            Amp('practice', api_key='test', variant=variant)
    assert calls == []
    with Amp('practice', api_key='test', variant='vanilla') as amp:
        for prompt in ('  First raw prompt\n', 'Second raw prompt'):
            amp.ask(prompt)
            assert calls[-1] == {'configuration': 'practice', 'variant': 'vanilla', 'messages': [{'role': 'user', 'content': prompt}]}
        assert amp._messages == [] and amp._conversation_id is None


def test_public_amp_client():
    assert "Mentor" not in sdk.__all__
    with Amp("practice", api_key="test-key", variant="amp") as amp:
        assert amp._client.timeout.read == 420


def test_accepted_request_polls_and_keeps_job_id_without_resubmitting(monkeypatch):
    identifier = 'a' * 32
    calls = []
    def handle(request):
        calls.append((request.method, request.url.path))
        if request.method == 'POST':
            return httpx.Response(202, json={'job_id': identifier, 'status': 'queued'})
        return httpx.Response(200, json={'job_id': identifier, 'status': 'completed', 'result': {'response': 'Synthetic answer', 'request_id': identifier, 'model': 'test', 'configuration_version': 'v1'}})
    real_client = httpx.Client
    monkeypatch.setattr(httpx, 'Client', lambda **kw: real_client(**kw, transport=httpx.MockTransport(handle)))
    monkeypatch.setattr(time, 'sleep', lambda seconds: None)
    with Amp('practice', api_key='test') as amp:
        assert amp.ask('Synthetic question').text == 'Synthetic answer'
        assert amp.last_job_id == identifier
    assert calls == [('POST', '/v1/chat'), ('GET', '/v1/jobs/' + identifier)]


@pytest.mark.parametrize("status", [404, 401, 403, 429, 503])
def test_discovery_rollout_only_falls_back_for_missing_route(monkeypatch, status):
    paths = []

    def handle(request):
        paths.append(request.url.path)
        if request.url.path == "/v1/amps":
            return httpx.Response(status, json={"detail": "Discovery unavailable"})
        return httpx.Response(200, json={"mentors": [], "capabilities": ["example"]})

    client = httpx.Client
    monkeypatch.setattr(httpx, "Client", lambda **kw: client(**kw, transport=httpx.MockTransport(handle)))
    with sdk.Amp("sample", api_key="test") as amp:
        if status == 404:
            assert amp.list_amps() == {"amps": [], "capabilities": ["example"]}
            assert paths == ["/v1/amps", "/v1/mentors"]
        else:
            with pytest.raises(MelitraError) as error:
                amp.list_amps()
            assert error.value.status_code == status
            assert paths == ["/v1/amps"]


def test_constitution_sdk_paths_and_field_changes(monkeypatch):
    import json

    calls = []
    def handle(req):
        calls.append((req.method, req.url.raw_path.decode(), json.loads(req.content) if req.content else None))
        return httpx.Response(200, json={})

    real_client = httpx.Client
    monkeypatch.setattr(httpx, 'Client', lambda **kw: real_client(**kw, transport=httpx.MockTransport(handle)))
    workspace = "ws_" + "a" * 32
    route = f"/v1/builder/workspaces/{workspace}/constitution-draft"
    artifact = "artifact_" + "b" * 32
    with sdk.Amp('example', api_key='test') as amp:
        amp.get_constitution_template()
        amp.get_constitution_draft(workspace)
        amp.update_constitution_fields(workspace, revision="r1", fields={"voice":"Direct","review_cadence":None})
        amp.pin_constitution_draft(workspace, revision="r2")
        amp.get_constitution_draft(workspace, artifact_id=artifact)
        amp.update_constitution_fields(workspace, revision="r2", fields={"voice":"Warm"}, artifact_id=artifact)
        amp.pin_constitution_draft(workspace, revision="r3", artifact_id=artifact)
    assert calls == [("GET","/v1/builder/constitution-template",None), ("GET",route,None),
                     ("PATCH",route,{"revision":"r1","fields":{"voice":"Direct","review_cadence":None}}),
                     ("POST",route+"/pin",{"revision":"r2"}), ("GET",route+"?artifact_id="+artifact,None),
                     ("PATCH",route+"?artifact_id="+artifact,{"revision":"r2","fields":{"voice":"Warm"}}),
                     ("POST",route+"/pin?artifact_id="+artifact,{"revision":"r3"})]


@pytest.mark.parametrize("change,endpoint", [("pull/42", "pulls/42"), ("commit/abc1234", "commits/abc1234")])
def test_vibe_github_preview_and_request(monkeypatch, change, endpoint):
    from unittest.mock import Mock
    from melitra import builder, client, github

    link = "https://github.com/team/app/" + change
    patch = "diff --git a/app b/app\n+change"
    obj = Mock(data={"stage": "preview", "skillId": "test"}, web={}, record={"revision": "1"})
    obj.model.return_value = "answer"
    monkeypatch.setattr(builder, "authorize", lambda stage: "melitra")
    monkeypatch.setattr(builder, "workspace", lambda *args: {"id": "ws", "name": "Coach"})
    monkeypatch.setattr(builder, "Build", lambda *args, **kw: obj)
    monkeypatch.setattr(client, "credits", lambda: {"remaining": 25})
    # A paid account: the balance carries no Free plan fields.
    monkeypatch.setattr(builder, "api", lambda path, **kw: {"used": 0, "limit": 25, "remaining": 25})
    monkeypatch.setattr(github, "credentials", lambda: "private-token")

    def fetch(request):
        assert str(request.url) == "https://api.github.com/repos/team/app/" + endpoint
        assert request.headers["authorization"] == "Bearer private-token"
        assert request.headers["accept"] == "application/vnd.github.diff"
        return httpx.Response(200, text=patch)

    with httpx.Client(transport=httpx.MockTransport(fetch)) as transport:
        monkeypatch.setattr(github.httpx, "stream", transport.stream)
        flag = "pr" if change.startswith("pull") else "commit"
        preview = sdk.run("build", "vibe", "Coach", prompt="Review", preview_only=True, **{flag: link})
        assert patch in preview["prompt"]
        obj.model.assert_not_called()
        obj.save.assert_not_called()
        result = sdk.run("build", "vibe", "Coach", prompt="Review\n" + link, max_credits=1)
        assert result["response"] == "answer"
        obj.model.assert_called_once_with("preview", preview["prompt"], "Vibe check 1")
        assert obj.data["previews"][0]["prompt"] == "Review\n" + link
        assert "private-token" not in preview["prompt"]


def test_report_normalizes_legacy_classification_and_rejects_malformed_values():
    item = {"id": "item", "text": "Check the decision"}
    data = {
        "id": "report_" + "a" * 32,
        "revision": 1,
        "summary": item,
        "comments": [dict(item, classification="neutral")],
        "next_steps": [],
    }
    with Amp("practice", api_key="test") as amp:
        report = sdk.Report(amp, data)
        assert report.comments[0].classification == "coachable_moment"
        assert report.to_dict()["comments"][0]["classification"] == "coachable_moment"
        assert data["comments"][0]["classification"] == "neutral"
        data["comments"][0]["classification"] = []
        with pytest.raises(MelitraError, match="Invalid comment classification"):
            sdk.Report(amp, data)


def test_legacy_studio_client_uses_public_chat_wire_contract():
    from melitra import Amp, Mentor

    for client, timeout in [(Mentor, 120), (Amp, 420)]:
        with client("sample", api_key="test", variant="mentor") as handle:
            assert handle._variant == "multi"
            assert handle._client.timeout.read == timeout


@pytest.mark.parametrize("failure", ["timeout", "invalid_json", "missing_status", "wrong_id", "rate_limited"])
def test_interrupted_job_polling_preserves_recovery_id(monkeypatch, failure):
    identifier = "b" * 32
    calls = []
    real_client = httpx.Client

    def handle(request):
        calls.append((request.method, request.url.path))
        if request.method == "POST":
            return httpx.Response(202, json={"job_id": identifier, "status": "queued"})
        if len(calls) == 2:
            if failure == "timeout":
                raise httpx.ReadTimeout("synthetic timeout", request=request)
            if failure == "invalid_json":
                return httpx.Response(200, text="not JSON")
            if failure == "missing_status":
                return httpx.Response(200, json={"job_id": identifier})
            if failure == "wrong_id":
                return httpx.Response(200, json={"job_id": "c" * 32, "status": "queued"})
            return httpx.Response(429, headers={"Retry-After": "30"})
        return httpx.Response(200, json={"job_id": identifier, "status": "completed"})

    monkeypatch.setattr(httpx, "Client", lambda **kw: real_client(**kw, transport=httpx.MockTransport(handle)))
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    with sdk.Multi("practice", api_key="test-key") as client:
        with pytest.raises(MelitraError) as error:
            client.ask("Synthetic question")
        if failure == "rate_limited":
            assert error.value.status_code == 429
            assert error.value.retry_after == "30"
        if failure == "timeout":
            assert error.value.status_code is None
            assert error.value.retry_after is None
        assert client.last_job_id == identifier
        assert client._messages == []
        assert client.get_job(client.last_job_id)["status"] == "completed"
    assert calls == [
        ("POST", "/v1/chat"),
        ("GET", "/v1/jobs/" + identifier),
        ("GET", "/v1/jobs/" + identifier),
    ]


@pytest.mark.parametrize(
    "malformed",
    ["invalid_json", "missing_status", "empty_status", "non_string_status", "invalid_status"],
)
def test_malformed_accepted_job_raises_sdk_error(monkeypatch, malformed):
    identifier = "d" * 32
    calls = []
    real_client = httpx.Client

    def handle(request):
        calls.append((request.method, request.url.path))
        if request.method == "GET":
            return httpx.Response(404)
        if malformed == "invalid_json":
            return httpx.Response(202, text="not JSON")
        job = {"job_id": identifier}
        if malformed == "invalid_status":
            job["status"] = "unexpected"
        elif malformed == "empty_status":
            job["status"] = ""
        elif malformed == "non_string_status":
            job["status"] = 7
        return httpx.Response(202, json=job)

    monkeypatch.setattr(httpx, "Client", lambda **kw: real_client(**kw, transport=httpx.MockTransport(handle)))
    with sdk.Multi("practice", api_key="test-key") as client:
        with pytest.raises(MelitraError, match="[Ii]nvalid.*do not resubmit"):
            client.ask("Synthetic question")
        assert client._messages == []
        if malformed == "invalid_status":
            assert client.last_job_id == identifier
            with pytest.raises(MelitraError) as error:
                client.get_job(client.last_job_id)
            assert error.value.status_code == 404
            assert error.value.retry_after is None
        else:
            assert client.last_job_id is None
    expected = [("POST", "/v1/chat")]
    if malformed == "invalid_status":
        expected.append(("GET", "/v1/jobs/" + identifier))
    assert calls == expected


@pytest.mark.parametrize(
    "failure", ["timeout", "rate_limited", "invalid_json", "missing_result", None]
)
def test_completed_job_result_refetch_is_bounded(monkeypatch, failure):
    identifier = "e" * 32
    calls = []
    real_client = httpx.Client

    def handle(request):
        calls.append((request.method, request.url.path))
        if request.method == "POST":
            return httpx.Response(202, json={"job_id": identifier, "status": "completed"})
        if failure == "timeout":
            raise httpx.ReadTimeout("synthetic timeout", request=request)
        if failure == "rate_limited":
            return httpx.Response(429, headers={"Retry-After": "30"})
        if failure == "invalid_json":
            return httpx.Response(200, text="not JSON")
        job = {"job_id": identifier, "status": "completed"}
        if failure is None:
            job["result"] = {
                "response": "Synthetic answer",
                "request_id": identifier,
                "model": "test",
                "configuration_version": "v1",
            }
        return httpx.Response(200, json=job)

    monkeypatch.setattr(httpx, "Client", lambda **kw: real_client(**kw, transport=httpx.MockTransport(handle)))
    with sdk.Multi("practice", api_key="test-key") as client:
        if failure is None:
            assert client.ask("Synthetic question").text == "Synthetic answer"
        else:
            with pytest.raises(MelitraError, match="The completed result is unavailable") as error:
                client.ask("Synthetic question")
            assert error.value.status_code == (429 if failure == "rate_limited" else None)
            assert error.value.retry_after == ("30" if failure == "rate_limited" else None)
            assert client._messages == []
        assert client.last_job_id == identifier
    assert calls == [("POST", "/v1/chat"), ("GET", "/v1/jobs/" + identifier)]


@pytest.mark.parametrize("malformed", ["missing_status", "invalid_json"])
def test_malformed_acceptance_clears_previous_job_id(monkeypatch, malformed):
    first_id = "a" * 32
    second_id = "b" * 32
    calls = []
    real_client = httpx.Client

    def handle(request):
        calls.append((request.method, request.url.path))
        if len(calls) == 1:
            return httpx.Response(202, json={"job_id": first_id, "status": "queued"})
        if len(calls) == 2:
            return httpx.Response(200, json={
                "job_id": first_id,
                "status": "completed",
                "result": {
                    "response": "First answer",
                    "request_id": first_id,
                    "model": "test",
                    "configuration_version": "v1",
                },
            })
        if malformed == "invalid_json":
            return httpx.Response(202, text="not JSON")
        return httpx.Response(202, json={"job_id": second_id})

    monkeypatch.setattr(httpx, "Client", lambda **kw: real_client(**kw, transport=httpx.MockTransport(handle)))
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    with sdk.Multi("practice", api_key="test-key") as client:
        assert client.ask("First question").text == "First answer"
        assert client.last_job_id == first_id
        messages = list(client._messages)
        with pytest.raises(MelitraError, match="Invalid accepted request; do not resubmit"):
            client.ask("Second question")
        assert client.last_job_id is None
        assert client._messages == messages
    assert calls == [
        ("POST", "/v1/chat"),
        ("GET", "/v1/jobs/" + first_id),
        ("POST", "/v1/chat"),
    ]
