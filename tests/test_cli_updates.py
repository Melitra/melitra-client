"""No real release fetches, installs, or writes outside temporary directories."""
import argparse
import base64
import hashlib
import subprocess
import io
import json
import sys
from unittest.mock import Mock

import pytest

from melitra import release_verify, share, updates

RELEASE = {"version": "0.10.0", "sha256": hashlib.sha256(b"synthetic-wheel").hexdigest()}


def write_signed_manifest(wheel, version, signer, private, destination):
    # Exercise the verification contract with an independent producer in the Python-only CI image.
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    payload = f"melitra-cli-release-v1\n{signer}\n{version}\n{digest}\n".encode("ascii")
    signature = subprocess.check_output(["/usr/bin/openssl", "dgst", "-sha256", "-sign", str(private)],
                                        input=payload)
    destination.write_text(json.dumps({
        "version": version, "sha256": digest, "signer": signer,
        "signature": base64.b64encode(signature).decode("ascii"),
    }))


@pytest.fixture(scope="module")
def signed(tmp_path_factory):
    directory = tmp_path_factory.mktemp("release-signing")
    keys = directory / "trusted"
    keys.mkdir()
    (keys / "minimum-version").write_text("0.9.0")
    for name in ("previous", "current"):
        private = directory / (name + ".key")
        subprocess.run(["/usr/bin/openssl", "genrsa", "-out", str(private), "3072"], check=True, capture_output=True)
        subprocess.run(["/usr/bin/openssl", "rsa", "-in", str(private), "-pubout",
                        "-out", str(keys / (name + ".pem"))], check=True, capture_output=True)

    def manifest(version=RELEASE["version"], name="current"):
        wheel = directory / f"melitra-{version}-py3-none-any.whl"
        wheel.write_bytes(b"synthetic-wheel")
        dest = directory / f"{name}-{version}.json"
        if not dest.exists():
            write_signed_manifest(wheel, version, name, directory / (name + ".key"), dest)
        return dest.read_bytes()

    return keys, manifest



@pytest.fixture
def checker(tmp_path, monkeypatch, signed):
    keys, manifest = signed
    monkeypatch.setattr(release_verify, "TRUST", keys)
    monkeypatch.setattr(share, "ROOT", tmp_path)
    monkeypatch.setattr(updates, "VERSION", "0.9.0")
    opener = Mock()
    opener.open.side_effect = lambda *args, **kwargs: io.BytesIO(manifest())
    monkeypatch.setattr(updates, "build_opener", lambda redirect: opener)
    parser = argparse.ArgumentParser()
    updates.register_update(parser.add_subparsers())

    def command(*options):
        updates.update_command(parser.parse_args(["update", *options]))

    return command, opener


def test_check_returns_pinned_instructions_for_numeric_upgrade(checker, capsys, signed):
    command, opener = checker
    command()
    output = capsys.readouterr().out
    assert 'python -m pip install --upgrade "https://melitra.com/assets/melitra-0.10.0-py3-none-any.whl#sha256=' + RELEASE["sha256"] + '"' in output
    req = opener.open.call_args.args[0]
    assert req.full_url == "https://melitra.com/assets/melitra-cli.json"
    assert req.data is None and set(req.headers) == {"User-agent", "Accept"}
    opener.open.side_effect = lambda *args, **kwargs: io.BytesIO(signed[1]("0.8.9"))
    with pytest.raises(RuntimeError, match="Could not verify"):
        command("--check")


@pytest.mark.parametrize("bad", [
    b'{"version":"0.11.0"}', b"[]", b" " * 4097,
    json.dumps(RELEASE | {"version": '1.0.0"; echo bad'}).encode(),
    json.dumps(RELEASE | {"sha256": "unverified"}).encode(),
])
def test_corrupt_manifest_never_yields_upgrade_command(checker, bad, capsys):
    command, opener = checker
    opener.open.side_effect = lambda *args, **kwargs: io.BytesIO(bad)
    with pytest.raises(RuntimeError, match="Could not verify"):
        command()
    assert "pip install" not in capsys.readouterr().out


def test_daily_notice_requires_opt_in_and_tty_and_throttles_failures(checker, monkeypatch, capsys):
    command, opener = checker
    clock = Mock(return_value=2_000_000)
    monkeypatch.setattr(updates.time, "time", clock)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True)
    updates.notify_update()
    command("--enable")
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    updates.notify_update()
    opener.open.assert_not_called()
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    updates.notify_update()
    updates.notify_update()
    opener.open.assert_called_once()
    assert opener.open.call_args.kwargs["timeout"] < 1
    assert "0.10.0" in capsys.readouterr().err
    clock.return_value += 86400
    opener.open.side_effect = TimeoutError()
    updates.notify_update()
    updates.notify_update()
    assert opener.open.call_count == 2 and not capsys.readouterr().err
    command("--disable")
    clock.return_value += 86400
    updates.notify_update()
    assert opener.open.call_count == 2


def test_install_is_explicit_and_only_uses_current_interpreter_and_pinned_wheel(checker, monkeypatch, signed):
    command, opener = checker
    install = Mock()
    monkeypatch.setattr(updates, "run_installer", install)
    command("--check")
    install.assert_not_called()
    command("--install")
    args = install.call_args.args[0]
    assert args[:3] == [sys.executable, "-m", "pip"]
    assert {"--upgrade", "--isolated", "--no-index", "--no-deps"}.issubset(args)
    assert args[-1] == "https://melitra.com/assets/melitra-0.10.0-py3-none-any.whl#sha256=" + RELEASE["sha256"]
    assert install.call_args.kwargs == {"check": True}
    opener.open.side_effect = lambda *args, **kwargs: io.BytesIO(signed[1]("0.9.0"))
    command("--install")
    assert install.call_count == 1


def test_version_uses_source_when_installed_copy_is_stale(tmp_path, monkeypatch):
    source = tmp_path / "src" / "melitra" / "updates.py"
    monkeypatch.setattr(updates, "__file__", str(source))
    monkeypatch.setattr(updates.metadata, "version", lambda package: "0.8.0")
    (tmp_path / "pyproject.toml").write_text('[project]\nversion = "0.9.0"\n')
    assert updates._installed_version() == "0.9.0"
    monkeypatch.setattr(updates, "__file__", str(tmp_path / "site-packages" / "melitra" / "updates.py"))
    assert updates._installed_version() == "0.8.0"


def test_first_install_digest_and_key_rotation(signed, tmp_path):
    from shutil import copyfile
    keys, sign = signed
    policy = tmp_path / "trust"
    policy.mkdir()
    (policy / "minimum-version").write_text("0.9.0")
    copyfile(keys / "previous.pem", policy / "previous.pem")
    manifest = tmp_path / "manifest.json"
    wheel = tmp_path / "melitra-0.10.0-py3-none-any.whl"
    wheel.write_bytes(b"synthetic-wheel")
    manifest.write_bytes(sign(name="previous"))
    assert release_verify.verify_wheel(manifest, wheel, policy).endswith("#sha256=" + RELEASE["sha256"])
    manifest.write_bytes(sign())
    with pytest.raises(ValueError):
        release_verify.verify_wheel(manifest, wheel, policy)
    copyfile(keys / "current.pem", policy / "current.pem")
    assert release_verify.verify_wheel(manifest, wheel, policy)
    wheel.write_bytes(b"wrong wheel")
    with pytest.raises(ValueError, match="digest"):
        release_verify.verify_wheel(manifest, wheel, policy)
    (policy / "previous.pem").unlink()
    with pytest.raises(ValueError):
        release_verify.verify_manifest(sign(name="previous"), policy)
    altered = json.loads(sign()) | {"version": "0.11.0"}
    with pytest.raises(ValueError):
        release_verify.verify_manifest(json.dumps(altered).encode(), policy)


def test_rollback_rejected_above_policy_floor(checker, monkeypatch):
    monkeypatch.setattr(updates, "VERSION", "0.11.0")
    with pytest.raises(RuntimeError, match="older"):
        checker[0]("--install")


@pytest.mark.parametrize("managed_by_uv", [False, True])
def test_verified_first_install_and_update_in_isolated_environment(signed, tmp_path, monkeypatch, managed_by_uv):
    """Install local fixture wheels with real pip, without any remote service or package index."""
    import venv
    import zipfile

    if managed_by_uv and not updates.shutil.which("uv"):
        pytest.skip("uv is not installed")
    monkeypatch.delenv("PYTHONPATH", raising=False)
    monkeypatch.setenv("UV_CACHE_DIR", str(tmp_path / "cache"))
    keys, _ = signed
    environment = tmp_path / "venv"
    venv.create(environment, with_pip=True)
    python = environment / "bin" / "python"
    registry = tmp_path / "assets"
    registry.mkdir()
    manifest = registry / "melitra-cli.json"

    def publish_fixture(version, signer):
        filename = f"melitra-{version}-py3-none-any.whl"
        wheel = registry / filename
        dist = f"melitra-{version}.dist-info"
        with zipfile.ZipFile(wheel, "w") as archive:
            archive.writestr(f"{dist}/METADATA", f"Metadata-Version: 2.1\nName: melitra\nVersion: {version}\n")
            archive.writestr(f"{dist}/WHEEL", "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n")
            archive.writestr(f"{dist}/RECORD", "".join(f"{dist}/{part},,\n" for part in ("METADATA","WHEEL","RECORD")))
        write_signed_manifest(wheel, version, signer, keys.parent / (signer + ".key"), manifest)
        return wheel

    def installed():
        return subprocess.check_output([str(python), "-c", "from importlib.metadata import version; print(version('melitra'))"],
                                       text=True).strip()

    first = publish_fixture("50.0.0", "previous")
    monkeypatch.setattr(release_verify, "TRUST", keys)
    monkeypatch.setattr(sys, "executable", str(python))
    monkeypatch.setattr(sys, "argv", ["verifier", str(manifest), str(first), "--install"])
    release_verify.main()
    assert installed() == "50.0.0"

    publish_fixture("50.0.1", "current")
    monkeypatch.setattr(updates, "ASSETS", registry.as_uri() + "/")
    monkeypatch.setattr(updates, "VERSION", "50.0.0")
    monkeypatch.setattr(sys, "prefix", str(environment))
    if managed_by_uv:
        (environment / "uv-receipt.toml").touch()
    args = argparse.Namespace(enable=False, disable=False, install=True)
    updates.update_command(args)
    assert installed() == "50.0.1"


@pytest.mark.parametrize("approve", [True, False])
def test_menu_update_requires_consent_then_reopens(checker, monkeypatch, approve):
    command, _ = checker
    command("--enable")
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True)
    monkeypatch.setattr(updates.ui, "confirm", lambda message: approve)
    install, restart = Mock(), Mock()
    monkeypatch.setattr(updates, "_install", install)
    monkeypatch.setattr(updates.os, "execl", restart)
    updates.notify_update(menu="menu")
    assert install.call_count == restart.call_count == int(approve)
    if approve:
        assert install.call_args.args[0].endswith("#sha256=" + RELEASE["sha256"])
        assert restart.call_args.args[-1] == "menu"


def test_uv_tool_upgrade_targets_its_own_interpreter(checker, tmp_path, monkeypatch):
    command, _ = checker
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    (tmp_path / "uv-receipt.toml").touch()
    monkeypatch.setattr(updates.shutil, "which", lambda name: "/tools/uv")
    install = Mock()
    monkeypatch.setattr(updates, "run_installer", install)
    command("--install")
    args = install.call_args.args[0]
    assert args == ["/tools/uv", "pip", "install", "--python", sys.executable, "--no-index", "--no-deps",
                    "--require-hashes", "-r", "-"]
    assert install.call_args.kwargs["input"].decode().strip().endswith("--hash=sha256:" + RELEASE["sha256"])
