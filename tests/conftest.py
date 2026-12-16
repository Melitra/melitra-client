"""Keep every test away from the developer's saved Melitra sign-in and the live API."""
import pytest

from melitra import client, share


@pytest.fixture(autouse=True)
def private_melitra_home(tmp_path_factory, monkeypatch):
    home = tmp_path_factory.mktemp("home")
    home.chmod(0o700)
    root = home / ".melitra"
    monkeypatch.setattr(client, "ROOT", root)
    monkeypatch.setattr(share, "ROOT", root)
    return root
