"""User-scoped prompt hooks for Codex and Claude Code."""
import json
import os
import shlex
import sys
from pathlib import Path

from .client import store
from .host import EVENT, HOSTS
from .hosted_templates import find_template, published_templates
from .settings import save_preferences
from .share import access, install
from .terminal import status
from .ui import confirm

_HOSTS = {
    "codex": ("CODEX_HOME", ".codex", "hooks.json"),
    "claude": ("CLAUDE_CONFIG_DIR", ".claude", "settings.json"),
}
_LABEL = "Checking Melitra Multi participation"
# The npm client recognizes this prefix without running the configured executable.
_GUEST_GUARD = 'if [ "${MELITRA_SESSION_GUEST:-}" = 1 ]; then echo "{}"; exit 0; fi; '


def register_integration(sub):
    for command, action in (("connect", "Install"), ("disconnect", "Remove")):
        parser = sub.add_parser(command, help=f"{action} a user-wide Melitra prompt hook")
        parser.add_argument("host", choices=HOSTS)
        if command == "connect":
            source = parser.add_mutually_exclusive_group()
            source.add_argument("--plugin", type=Path, metavar="ZIP", help="Install this shared Multi as the global default")
            source.add_argument("--template", metavar="NAME", help="Invite a pre-built Multi using your own credits")
            source.add_argument("--token", action="store_true", help="Read private access from a hidden prompt or stdin and set the global Multi")
            parser.add_argument("--name", help="Local display name for the new Multi")
            parser.add_argument("--yes", action="store_true", help="Accept prompt sharing and the displayed credit charges")


def _config_path(host):
    env, folder, filename = _HOSTS[host]
    override = os.environ.get(env)
    directory = Path(override).expanduser() if override else Path.home() / folder
    if not directory.is_absolute():
        raise ValueError(f"Set {env} to an absolute directory.")
    return directory / filename


def _handler(host, template=None):
    # A project can put its own executable or Python package on the search path.
    executable = Path(sys.argv[0])
    if executable.name != "melitra" or not executable.is_absolute():
        executable = Path(sys.executable).with_name("melitra")
    if not executable.is_file() or not os.access(executable, os.X_OK):
        raise ValueError("Run melitra connect using the installed melitra executable.")
    command = [str(executable), "hook", host]
    if template:
        command.extend(["--template", template["id"], template["name"]])
    return {
        "type": "command",
        "command": shlex.join(command),
        "timeout": 45,
        "statusMessage": _LABEL,
    }


def _owned(handler, host):
    if not isinstance(handler, dict) or handler.get("type") != "command" or handler.get("statusMessage") != _LABEL:
        return False
    command = handler.get("command")
    if not isinstance(command, str):
        return False
    command = command.removeprefix(_GUEST_GUARD)
    try:
        args = shlex.split(command)
    except ValueError:
        return False
    return (args[1:3] == ["hook", host] and (len(args) == 3 or (len(args) == 6 and args[3] == "--template"))
            and Path(args[0]).is_absolute()
            and Path(args[0]).name == "melitra" and shlex.join(args) == command)


def _update_event(config, host, handler, event):
    group_to_add = {"hooks": [handler]}
    if event == "SessionStart":
        group_to_add["matcher"] = "startup|resume"
    hooks = config.get("hooks", {})
    if not isinstance(hooks, dict) or not isinstance(hooks.get(event, []), list):
        raise ValueError(f"Expected a hooks object with a {event} list.")
    groups = []
    changed = False
    installed = False
    for group in hooks.get(event, []):
        if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
            raise ValueError(f"Expected a hooks list in each {event} entry.")
        keep = [item for item in group["hooks"] if not _owned(item, host)]
        if keep == group["hooks"]:
            groups.append(group)
        else:
            changed = True
            if handler and not installed:
                groups.append(group_to_add)
                installed = True
            if keep:
                groups.append({**group, "hooks": keep})
    if handler and not installed:
        groups.append(group_to_add)
    if groups and groups != hooks.get(event):
        config["hooks"] = {**hooks, event: groups}
        return True
    if not groups and changed:
        del hooks[event]
        return True
    return False


def _update(config, host, handler):
    changed = _update_event(config, host, handler, EVENT)
    if host == "claude":
        startup = {**handler, "timeout": 5} if handler else None
        changed = _update_event(config, host, startup, "SessionStart") or changed
    return changed


def _read(path):
    if path.is_symlink():
        raise ValueError(f"Refusing to replace a symlink at {path}.")
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _save_hook(path, host, handler):
    import fcntl

    if handler is None and not path.parent.exists():
        return False
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory = os.open(path.parent, os.O_RDONLY)
    try:
        # Serialize parallel connect/disconnect calls across atomic replacements.
        fcntl.flock(directory, fcntl.LOCK_EX)
        previous = _read(path)
        config = json.loads(previous) if previous is not None else {}
        if not isinstance(config, dict):
            raise ValueError(f"Expected a JSON object in {path}.")
        if not _update(config, host, handler):
            return False
        if previous != _read(path):
            raise RuntimeError(f"{path} changed. Run the command again.")
        store(path, json.dumps(config, indent=2, ensure_ascii=False) + "\n")
        return True
    finally:
        os.close(directory)


def integration_command(args):
    if os.name != "posix":
        raise RuntimeError("Melitra hook installation currently requires a POSIX shell.")
    host = args.host
    path = _config_path(host)
    if args.command == "disconnect":
        removed = _save_hook(path, host, None)
        status(f"Removed the Melitra hook from {path}." if removed else f"No Melitra hook in {path}.")
        return

    if args.name is not None and not (args.plugin or args.token):
        raise ValueError("Use --name with --plugin or --token.")
    template = find_template(published_templates(), args.template) if args.template else None
    handler = _handler(host, template)
    handler["command"] = _GUEST_GUARD + handler["command"]
    status(f"Install a user-wide prompt hook in {path}?")
    if template:
        status(f"{template['name']} participates when you invite it with @Melitra. Each reply uses 1 of your credits.")
    else:
        status("Across all projects, Melitra checks each prompt locally and participates automatically by default.")
    status("The selected hosted Multi receives qualifying prompts, including pasted content, host name and permission mode.")
    if host == "claude":
        status("Claude Code can also submit scheduled tasks, subagent reports and messages from other sessions.")
    if not template:
        status("The host controls files and tools. The creator pays 1 credit per trial call or 2 per registry call.")
    if args.plugin or args.token:
        status("This installs the shared Multi and selects it globally for all connected hosts.")
    elif not template:
        status("With several Multis, choose one with melitra settings multi NAME. Calls wait for a selection.")
    status("Pause with melitra settings participation off. Project settings take precedence.")
    if not args.yes:
        if not sys.stdin.isatty():
            raise ValueError("Run interactively or pass --yes to accept these terms.")
        if not confirm("Enable Melitra for this host?"):
            status("Cancelled.")
            return
    if args.plugin or args.token:
        # Check the host configuration before changing the preferred Amp.
        current = _read(path)
        if current is not None:
            config = json.loads(current)
            if not isinstance(config, dict):
                raise ValueError(f"Expected a JSON object in {path}.")
            _update(config, host, handler)
        identifier = install(args.plugin, name=args.name) if args.plugin else access(name=args.name)
        if not identifier:
            status("Cancelled.")
            return
        save_preferences(None, {"amp": identifier})
    changed = _save_hook(path, host, handler)
    status(f"Installed Melitra in {path}." if changed else f"Melitra is already installed in {path}.")
    if host == "codex":
        status("Review and trust the Melitra hook in Codex with /hooks or Settings > Hooks before it can run.")
    elif not template:
        status("Run claude in your project. Melitra joins automatically. Check /hooks in Claude Code for details.")
    if template:
        status(f"Start or resume {HOSTS[host]} with the hook enabled. Invite {template['name']} with: @Melitra What should we try first?")
