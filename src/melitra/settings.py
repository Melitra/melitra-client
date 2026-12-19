"""User-owned preferences for coding agent participation and Multi selection."""
import hashlib
import json
import os
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from . import share
from .client import diagnostics_enabled, store
from .discovery import installed_multis, select_multi
from .multi_names import SPONSORED_MULTI_NAME


MODES = ("always", "manual", "off")


@dataclass(frozen=True)
class Settings:
    participation: str
    amp: str | None
    participation_source: str
    amp_source: str


def _main_worktree(checkout: Path, marker: Path) -> Path | None:
    """Map a linked worktree to the checkout that owns its repository."""
    try:
        text = marker.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return None
    if not text.startswith("gitdir:"):
        return None
    gitdir = Path(text[len("gitdir:"):].strip())
    if not gitdir.is_absolute():
        gitdir = checkout / gitdir
    try:
        # Only linked worktrees have commondir. Submodules keep their own root.
        common = (gitdir / "commondir").read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return None
    common_dir = (gitdir / common).resolve()
    if common_dir.name != ".git" or not common_dir.is_dir():
        return None
    return common_dir.parent


def project_root(cwd: Path) -> Path:
    directory = cwd.resolve()
    for parent in (directory, *directory.parents):
        marker = parent / ".git"
        if marker.is_dir():
            return parent
        if marker.is_file():
            return _main_worktree(parent, marker) or parent
    return directory


def _settings_path(project: Path | None) -> Path:
    directory = share.ROOT / "settings"
    if project is None:
        return directory / "global.json"
    key = hashlib.sha256(os.fsencode(os.path.normcase(project))).hexdigest()
    return directory / f"project-{key}.json"


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (ValueError, RecursionError):
        data = None
    if isinstance(data, dict) and data and data.keys() <= {"amp", "participation"}:
        amp = data.get("amp")
        valid_amp = "amp" not in data or (isinstance(amp, str) and share.ID_PATTERN.fullmatch(amp))
        if valid_amp and data.get("participation", "always") in MODES:
            return data
    scope = "" if path.name == "global.json" else " --project"
    raise ValueError(f"Invalid settings in {path}. Repair the file or run melitra settings reset{scope}.")


def effective_settings(cwd: Path) -> Settings:
    global_values = _read(_settings_path(None))
    overrides = _read(_settings_path(project_root(cwd)))

    def source(key):
        if key in overrides:
            return "project"
        return "global" if key in global_values else "default"

    values = global_values | overrides
    return Settings(values.get("participation", "always"), values.get("amp"),
                    source("participation"), source("amp"))


@contextmanager
def _locked(path: Path):
    # Lock a stable sidecar because store() atomically replaces the data file.
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.with_suffix(".lock").open("a+b") as lock:
        if os.name == "nt":
            import msvcrt

            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(lock, fcntl.LOCK_EX)
        yield  # Closing the file releases either lock, including on failure.


def register_settings(sub):
    parser = sub.add_parser(
        "settings", aliases=["configs"], help="Show or change participation and the preferred Multi",
        description=(
            "Show effective settings. Changes apply globally unless you add --project. "
            "In connected coding agents, always checks every prompt locally for relevant work, "
            "manual waits for an explicit request like @Melitra, and off disables participation. "
            "You can still run melitra ask directly."
        ),
        epilog=f"Try melitra settings participation manual or melitra settings multi {SPONSORED_MULTI_NAME} --project.",
    )
    parser.add_argument("setting", nargs="?", choices=["participation", "multi", "amp", "diagnostics", "reset"],
                        help="Diagnostics is device-wide. Reset clears Multi and participation preferences in the selected scope.")
    parser.add_argument("value", nargs="?", help="always, manual, off, or an installed Multi name or ID")
    parser.add_argument("--multi", "--amp", dest="amp", metavar="NAME", help="Select a Multi by name or ID")
    parser.add_argument("--project", action="store_true", help="Save for this Git root or current directory")


def save_preferences(project, changes):
    path = _settings_path(project)
    with _locked(path):
        store(path, json.dumps(_read(path) | changes))


def settings_command(args):
    cwd = Path.cwd()
    project = project_root(cwd)
    changes = {}
    if args.setting == "diagnostics":
        if args.value not in ("on", "off") or args.project or args.amp is not None:
            raise ValueError("Use melitra settings diagnostics on or off for this device.")
        store(share.ROOT / "settings" / "diagnostics", args.value)
    elif args.setting == "participation":
        if args.value not in MODES:
            raise ValueError("Use melitra settings participation always, manual or off.")
        changes["participation"] = args.value
    elif args.setting in ("multi", "amp"):
        if args.value is None or args.amp is not None:
            raise ValueError("Use melitra settings multi NAME.")
    elif args.setting == "reset" and (args.value is not None or args.amp is not None):
        raise ValueError("Use melitra settings reset or melitra settings reset --project.")
    selector = args.value if args.setting in ("multi", "amp") else args.amp
    if selector is not None:
        changes["amp"] = select_multi(selector).identifier

    if changes or args.setting == "reset":
        scope = project if args.project else None
        if args.setting == "reset":
            path = _settings_path(scope)
            with _locked(path):
                path.unlink(missing_ok=True)
        else:
            save_preferences(scope, changes)
        print("Updated project settings." if args.project else "Updated global settings.")

    settings = effective_settings(cwd)
    if getattr(args, "command", None) == "configs":
        try:
            amp = select_multi(settings.amp)
        except (ValueError, RuntimeError):
            print("Choose a Multi with melitra settings multi NAME.")
        else:
            cost = share.credit_cost(amp.identifier)
            print(f"{amp.name} ▾ Configs")
            print(f"Creator pays {cost} credit{'s' if cost != 1 else ''} per request.")
        print(f"Feedback in coding agents · {settings.participation} ({settings.participation_source})")
        print(f"Project · {str(project)!r}")
        print("The Multi receives the current prompt when invoked. Your agent controls files and tools.")
        print("Choose always, manual or off. Example: melitra configs participation manual --project")
        return
    label = "Automatic"
    if settings.amp:
        label = next((amp.name for amp in installed_multis() if amp.identifier == settings.amp),
                     f"{settings.amp} (missing, choose another with melitra settings multi NAME)")
    print(f"Project        {str(project)!r}")
    print("CLI diagnostics  " + ("on" if diagnostics_enabled(share.ROOT) else "off"))
    print(f"Participation  {settings.participation} ({settings.participation_source})")
    print(f"Multi          {label} ({settings.amp_source})")
    print("Your coding agent controls file and tool access. The hosted Multi receives the current prompt when invoked.")
