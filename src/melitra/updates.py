"""Optional anonymous release checks. Upgrades are always user-run."""
import json
import os
import shutil
import re
import subprocess
import sys
import time
from http.client import HTTPException
from importlib import metadata
from subprocess import run as run_installer
from pathlib import Path
from urllib.request import Request, build_opener

from . import share, ui
from .client import NoRedirect, store
from . import release_verify
from .events import scripted
from .settings import _locked
from .terminal import status

ASSETS = "https://melitra.com/assets/"
RELEASE = r"[0-9]{1,8}\.[0-9]{1,8}\.[0-9]{1,8}"


def _installed_version():
    # When running from a checkout, site-packages may hold an older wheel.
    module = Path(__file__).resolve()
    project = module.parents[2] / "pyproject.toml"
    if module.parents[1].name == "src" and project.is_file():
        match = re.search(rf'^version = "({RELEASE})"$', project.read_text(encoding="utf-8"), re.M)
        if match:
            return match[1]
    try:
        return metadata.version("melitra")
    except metadata.PackageNotFoundError:
        return "unknown"


VERSION = _installed_version()


def register_update(sub):
    parser = sub.add_parser("update", help="Check for a newer CLI or manage daily notices",
                            description="Check melitra.com for a new wheel and print the upgrade command.")
    options = parser.add_mutually_exclusive_group()
    options.add_argument("--check", action="store_true", help="Check now (default)")
    options.add_argument("--install", action="store_true", help="Install the newer verified wheel in this Python environment")
    options.add_argument("--enable", action="store_true", help="Allow a daily interactive release check")
    options.add_argument("--disable", action="store_true", help="Stop automatic release checks")


def _check(timeout):
    req = Request(ASSETS + "melitra-cli.json", headers={"User-Agent": "Melitra-CLI", "Accept": "application/json"})
    try:
        with build_opener(NoRedirect).open(req, timeout=timeout) as response:
            data = response.read(4097)
        release, digest = release_verify.verify_manifest(data, release_verify.TRUST)
    except (OSError, ValueError, TypeError, HTTPException, subprocess.SubprocessError, RecursionError):
        raise RuntimeError("Could not verify the Melitra release. Try melitra update --check later.") from None

    if not re.fullmatch(RELEASE, VERSION):
        raise RuntimeError("Could not determine the installed Melitra release.")
    if release_verify.version_tuple(release) < release_verify.version_tuple(VERSION):
        raise RuntimeError("The signed release is older than this installation.")
    if release == VERSION:
        return None
    wheel = f"{ASSETS}melitra-{release}-py3-none-any.whl#sha256={digest}"
    return release, wheel


def _notice(release, wheel):
    if _uv_tool():
        return f"Melitra {release} is available (installed {VERSION}). Run melitra update --install."
    return (f"Melitra {release} is available (installed {VERSION}). In your Melitra environment, run\n"
            f'python -m pip install --upgrade "{wheel}"')


def update_command(args):
    if args.enable or args.disable:
        path = share.ROOT / "update-check.json"
        with _locked(path):
            if args.disable:
                path.unlink(missing_ok=True)
                print("Daily Melitra release checks disabled.")
            else:
                if not path.exists():
                    store(path, "0")
                print("Daily interactive release checks enabled. Run melitra update --disable to stop.")
        return
    available = _check(5)
    if not available:
        print(f"Melitra {VERSION} is up to date.")
        return
    release, wheel = available
    if not args.install:
        print(_notice(release, wheel))
        return
    _install(wheel)
    print(f"Installed Melitra {release}. Run melitra --version to verify.")


def _uv_tool():
    return (Path(sys.prefix) / "uv-receipt.toml").is_file()


def _install(wheel):
    options = {}
    if _uv_tool():
        uv = shutil.which("uv")
        if not uv:
            raise RuntimeError("Restore uv to PATH to upgrade this Melitra installation.")
        url, digest = wheel.rsplit("#sha256=", 1)
        command = [uv, "pip", "install", "--python", sys.executable, "--no-index", "--no-deps",
                   "--require-hashes", "-r", "-"]
        options["input"] = f"melitra @ {url} --hash=sha256:{digest}\n".encode()

    else:
        command = [sys.executable, "-m", "pip", "--isolated", "install", "--upgrade",
                   "--disable-pip-version-check", "--no-index", "--no-deps", "--no-input", wheel]
    try:
        run_installer(command, check=True, **options)
    except (OSError, subprocess.CalledProcessError):
        raise RuntimeError("Upgrade failed. Check your installer and environment permissions.") from None


def notify_update(*, menu=None):
    if scripted() or not sys.stdin.isatty() or not sys.stderr.isatty():
        return
    if menu and _uv_tool() and Path(__file__).resolve().parents[1].name == "src":
        # Keep editable preview installs on their checkout.
        return
    path = share.ROOT / "update-check.json"
    try:
        if not path.is_file():
            return
        with _locked(path):
            last = json.loads(path.read_text(encoding="utf-8"))
            now = int(time.time())
            if type(last) is not int or now - last < 86400:
                return
            # Claim this check before network I/O. Concurrent terminals and
            # transient failures must not cause a burst of release requests.
            store(path, str(now))
        available = _check(0.75)
        if available and menu:
            release, wheel = available
            if ui.confirm(f"↑ Melitra {release} is available. Update now?"):
                try:
                    _install(wheel)
                    os.execl(sys.executable, sys.executable, "-I", "-m", "melitra", menu)
                except (RuntimeError, OSError) as error:
                    status(str(error))
        elif available:
            status(_notice(*available))
    except (OSError, ValueError, RuntimeError):
        return
