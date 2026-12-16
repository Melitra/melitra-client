import io
import json
import os
from unittest.mock import MagicMock, Mock
from urllib.error import HTTPError

import pytest
from melitra import client, credentials, share

TOKEN = "mbc_" + "a" * 43


@pytest.mark.parametrize("name", ["builder-token", "access/skill_test"])
def test_private_files_and_unsafe_paths(tmp_path, name, monkeypatch):
    root = tmp_path / ".melitra"
    path = root / name
    credentials.save_secret(root, path, TOKEN)
    assert path.stat().st_mode & 0o777 == 0o600
    assert credentials.read_secret(root, path) == TOKEN
    path.chmod(0o644)
    with pytest.raises(ValueError):
        credentials.read_secret(root, path)
    path.unlink()
    adjacent = tmp_path / "adjacent"
    adjacent.write_text("fixture")
    path.symlink_to(adjacent)
    with pytest.raises(OSError):
        credentials.read_secret(root, path)
    credentials.save_secret(root, path, "replacement")
    assert adjacent.read_text() == "fixture"
    path.parent.chmod(0o777)
    with pytest.raises(ValueError):
        credentials.read_secret(root, path)
    path.parent.chmod(0o700)
    monkeypatch.setattr(os, "getuid", lambda: path.stat().st_uid + 1)
    with pytest.raises(ValueError):
        credentials.read_secret(root, path)


def test_linked_directory_rejected(tmp_path):
    root = tmp_path / "root"
    root.mkdir(mode=0o700)
    (root / "access").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(OSError):
        credentials.save_secret(root, root / "access" / "fixture", TOKEN)
    assert not (tmp_path / "fixture").exists()


@pytest.mark.parametrize("legacy", [True, False])
@pytest.mark.parametrize("offline", [True, False])
def test_logout_clears_one_saved_session(tmp_path, monkeypatch, legacy, offline):
    monkeypatch.setattr(client, "ROOT", tmp_path)
    identifier = client.LEGACY_CLIENT if legacy else "melitra-desktop-" + "b" * 64
    record = {"issuer": client.ISSUER, "access_token": TOKEN, "client_id": identifier}
    credentials.save_secret(tmp_path, tmp_path / "builder-token", TOKEN if legacy else json.dumps(record))
    credentials.save_secret(tmp_path, tmp_path / "access" / "other", "fixture")
    request = Mock(side_effect=TimeoutError() if offline else None)
    monkeypatch.setattr(client, "request", request)
    if offline:
        with pytest.raises(RuntimeError, match="unconfirmed"):
            client.logout()
    else:
        client.logout()
    assert request.call_args.args == ("/oauth/revoke", {"client_id": identifier, "token": TOKEN})
    assert not (tmp_path / "builder-token").exists()
    assert (tmp_path / "access" / "other").exists()


def test_public_error_omits_remote_text_and_preserves_retry(monkeypatch):
    opener = MagicMock()
    opener.open.side_effect = HTTPError("https://example.invalid", 429, "private fixture",
                                        {"Retry-After": "45"}, io.BytesIO(b'{"detail":"private fixture"}'))
    monkeypatch.setattr(client, "build_opener", lambda *args: opener)
    with pytest.raises(client.PublicHTTPError) as failure:
        client.request("/test")
    assert failure.value.status_code == 429 and failure.value.retry_after == "45"
    assert "private" not in str(failure.value) and "45 seconds" in str(failure.value)


def test_sign_in_page_shows_close_shortcuts_and_embedded_logo():
    page = client.callback_page("signed-in", "test-nonce")
    assert "⌘W" in page and "Ctrl+W" in page
    assert "window.close()" not in page
    assert '<img src="data:image/png;base64,' in page
