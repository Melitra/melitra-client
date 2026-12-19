import io
from unittest.mock import MagicMock

import pytest

from melitra import client
from melitra.updates import VERSION


@pytest.mark.parametrize("opt_out", [False, True])
@pytest.mark.parametrize("signed_in", [False, True])
@pytest.mark.parametrize("route", ["trial-amps", "amps"])
def test_invocation_credentials_and_client_metadata(tmp_path, monkeypatch, signed_in, route, opt_out):
    monkeypatch.setattr(client, "ROOT", tmp_path)
    proof = "mbc_" + "s" * 43
    if opt_out:
        client.store(tmp_path / "settings/diagnostics", "off")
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
    assert headers.get("User-agent") == (None if opt_out else "Melitra-CLI/" + VERSION)
    assert headers.get("X-melitra-caller-authorization") == ("Bearer " + proof if signed_in and not opt_out else None)

@pytest.mark.parametrize("path", ["/companion-amps/example/invoke", "/v1/studio/credits"])
def test_template_and_balance_calls_identify_cli_silently(monkeypatch, tmp_path, capsys, path):
    monkeypatch.setattr(client, "ROOT", tmp_path)
    opener = MagicMock()
    monkeypatch.setattr(client, "build_opener", lambda *args: opener)
    for expected in ("Melitra-CLI/" + VERSION, None):
        opener.open.return_value.__enter__.return_value = io.BytesIO(b"{}")
        assert client.request(path, token="example") == {}
        assert opener.open.call_args.args[0].get_header("User-agent") == expected
        client.store(tmp_path / "settings/diagnostics", "off")
    output = capsys.readouterr()
    assert output.out == ""
    assert "request_id" not in output.err and "HTTP" not in output.err
