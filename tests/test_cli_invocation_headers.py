import io
from unittest.mock import MagicMock
from urllib.error import HTTPError

import pytest

from melitra import client
from melitra.updates import VERSION


@pytest.mark.parametrize("signed_in", [False, True])
@pytest.mark.parametrize("route", ["trial-amps", "amps"])
def test_invocation_credentials_and_client_metadata(tmp_path, monkeypatch, signed_in, route):
    monkeypatch.setattr(client, "ROOT", tmp_path)
    proof = "mbc_" + "s" * 43
    if signed_in:
        client.save_secret(tmp_path, tmp_path / "builder-token", proof)
    path = f"/{route}/example/invoke"
    token = "amp_trial_" + "t" * 43
    opener = MagicMock()
    opener.open.return_value.__enter__.return_value = io.BytesIO(b"{}")
    monkeypatch.setattr(client, "build_opener", lambda *args: opener)

    client.request(path, {"prompt": "example"}, token=token)
    headers = dict(opener.open.call_args.args[0].header_items())
    assert headers["Authorization"] == "Bearer " + token
    assert headers["User-agent"] == "Melitra-CLI/" + VERSION
    assert headers.get("X-melitra-caller-authorization") == ("Bearer " + proof if signed_in else None)

@pytest.mark.parametrize("code", [200, 403])
@pytest.mark.parametrize("enabled,header,reported", [
    ("1", "a" * 32, True), ("0", "a" * 32, False), ("1", "invalid", False), ("1", None, False),
])
def test_request_diagnostics(monkeypatch, capsys, code, enabled, header, reported):
    monkeypatch.setenv("MELITRA_DIAGNOSTICS", enabled)
    headers = {"X-Request-ID": header} if header else {}
    opener = MagicMock()
    if code == 200:
        response = opener.open.return_value.__enter__.return_value
        response.headers = headers
        response.getcode.return_value = code
        response.read.return_value = b'{"answer":"test"}'
    else:
        opener.open.side_effect = HTTPError("https://example.invalid", code, "", headers, io.BytesIO())
    monkeypatch.setattr(client, "build_opener", lambda *args: opener)
    if code == 200:
        assert client.request("/test") == {"answer": "test"}
    else:
        with pytest.raises(client.PublicHTTPError):
            client.request("/test")
    output = capsys.readouterr()
    assert output.out == ""
    diagnostics = [line for line in output.err.splitlines() if "request_id=" in line]
    assert diagnostics == ([f"Melitra GET HTTP {code} request_id={header}"] if reported else [])
