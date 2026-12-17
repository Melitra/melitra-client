"""Melitra terminal client."""

import json
import sys
from pathlib import Path
from zipfile import BadZipFile

from .automation import run
from .builder import Build, authorize, paid_plan, require_paid_plan, workspace
from .cli_parser import INSTALL, INTRO, QUICK_START, build_parser
from .client import PlanRequired, api, credits, login, logout, status
from .context import prepare_context
from .discovery import forget_multi, installed_multis, select_multi
from .events import InputRequired
from .history import history_command, load_session
from .host import hook_command
from .integration import integration_command
from .multiplayer import (
    multiplayer_command,
    run_board,
)
from .session import run_ask, run_session
from .settings import effective_settings, settings_command
from .multi_names import fill
from .share import access, ask, check_id, install
from .snapshots import sources_command
from .terminal import banner, welcome_banner
from .ui import confirm, edit
from .updates import VERSION, notify_update, update_command


def build(args):
    with paid_plan():
        authorize("login")
        status("✓ Signed in to Melitra Builder")
        require_paid_plan(credits())
        build_steps(args)


def build_steps(args):
    if args.step == "list":
        for row in api("/workspaces", label="Loading workspaces"):
            print(row["name"], row["id"])
        return
    ws = workspace(args.name, args.step == "create")
    if args.step == "create":
        print(ws["id"])
        return
    obj = Build(ws, args.step in (None, "sources"))
    while True:
        stage = obj.data["stage"]
        current = {
            "sources": "sources",
            "interview": "interview",
            "preview": "vibe",
            "scorecard": "evals",
        }[stage]
        if obj.data.get("scorecard", {}).get("cases"):
            current = "scorecard"
        step = args.step or current
        if step == "share":
            step = "install-share"
        revisiting = step == "sources" or (
            step == "interview" and stage in ("preview", "scorecard")
        )
        if (
            step != current
            and not revisiting
            and not (step == "install-share" and current == "scorecard")
        ):
            raise ValueError(f"Resume with melitra build {current} or open Studio to revise.")
        mode = authorize(step if revisiting else stage)
        if mode == "own" and step in ("sources", "interview", "evals"):
            raise RuntimeError("Continue with the Builder plugin for your own compute provider.")
        if not args.step and step in ("vibe", "scorecard"):
            status('Edit saved answers with melitra build interview "' + ws["name"] + '"')
        if step in ("scorecard", "install-share"):
            if step == "scorecard":
                obj.results()
                credits()
                if args.step or not confirm("Continue to Install & Share?"):
                    break
            authorize("package")
            obj.distribute()
            break
        if step == "sources":
            done = obj.import_snapshot(args.snapshot) if args.snapshot else obj.sources(args.files)
        elif step == "interview":
            done = obj.interview()
        elif step == "vibe":
            done = obj.vibe()
        else:
            done = obj.evals()
        credits()
        if not done or args.step:
            break


def free_account():
    try:
        return api("/v1/studio/credits", label="Checking plan").get("plan") == "free"
    except (OSError, RuntimeError, ValueError, AttributeError):
        return False


def welcome():
    amps = installed_multis()
    interactive = sys.stdin.isatty() and sys.stdout.isatty()
    if interactive:
        if amps:
            return "session"
        welcome_banner()
        status("Use your Melitra account to browse pre-built Multis. Sign-in opens in your browser if needed.")
        return "templates"
    print(INTRO, flush=True)
    if amps:
        print("\nInstalled Multis", flush=True)
        for amp in amps:
            print(f"  {amp.name}", flush=True)
        print(
            '\nStart a session with melitra or use melitra ask "Your question" for one answer.',
            flush=True,
        )
    else:
        print(QUICK_START, flush=True)
        print(INSTALL, flush=True)
    print(
        "Run melitra connect claude once, then start Claude Code with claude. For Codex, run melitra connect codex.",
        flush=True,
    )
    print("Run melitra help for examples.", flush=True)


def ask_command(args):
    if args.command == "session" and args.resume is not None:
        saved = load_session(args.resume)
        return run_session(select_multi(saved.identifier), saved)
    selector = args.name if args.name is not None else effective_settings(Path.cwd()).amp
    amp = select_multi(selector, interactive=sys.stdin.isatty() and sys.stdout.isatty())
    if args.command == "session":
        return run_session(amp)
    status(f"Asking {amp.name}")
    status(f"Standalone · On request only · Folder {str(Path.cwd())!r}")
    status("The hosted Multi receives your input. Project files are never read automatically.")
    run_ask(amp.identifier, args.prompt, read_stdin=args.read_stdin)


def use(args):
    if args.plugin:
        if args.action != "access" or args.identifier or args.prompt:
            raise ValueError("Use melitra use access --plugin FILE.zip")
        install(args.plugin, name=args.amp_name)
        return
    if args.action == "list":
        amps = installed_multis()
        for identifier in sorted(amp.identifier for amp in amps):
            print(identifier)
        if not amps:
            status(INSTALL)
        return
    if not args.action:
        if not installed_multis():
            status(INSTALL)
            if sys.stdin.isatty():
                access()
            return
        amp = select_multi(interactive=sys.stdin.isatty())
        status(f"Asking {amp.name}")
        args.identifier = amp.identifier
    if args.action == "access" and not args.identifier:
        access(name=args.amp_name)
        return
    if not args.identifier:
        raise ValueError("Supply the ID from Install & Share.")
    check_id(args.identifier)
    if args.action == "access":
        if args.prompt:
            raise ValueError("Supply the token at the hidden prompt.")
        access(args.identifier, name=args.amp_name)
    elif args.action == "forget":
        forget_multi(args.identifier)
        status("Forgot this Multi on this device. Other recipients retain their access.")
    else:
        prompt = args.prompt or edit("Request · creator pays")
        ask(args.identifier, prompt, args.json)


def script(args):
    def send(event):
        print(json.dumps(event), file=sys.stderr, flush=True)

    try:
        if args.command == "ask":
            if prepare_context(args):
                return
        options = vars(args).copy()
        options.pop("json")
        events = options.pop("events")
        if args.command == "use":
            options["step"] = options.pop("action")
            options["name"] = options.pop("identifier")
        if args.command == "build":
            if args.files and args.step != "sources":
                raise ValueError("Supply files with build sources.")
            if args.export and not args.plugin:
                raise ValueError("Supply a plugin ZIP with --export.")
        result = run(**options, on_event=send if events else None)
    except KeyboardInterrupt:
        send({"event": "cancelled"})
        raise SystemExit(130)
    except (InputRequired, OSError, RuntimeError, ValueError, KeyError, BadZipFile) as exc:
        code = 3 if isinstance(exc, InputRequired) else 1
        error = {"event": "error", "code": code, "message": str(exc)}
        if getattr(exc, "upgrade_url", None):
            error["upgrade_url"] = exc.upgrade_url
        send(error)
        raise SystemExit(code)
    print(json.dumps(result))


def submit_feedback(log):
    limit = 20_000
    if log is None:
        if sys.stdin.isatty():
            status("Paste feedback or logs for Melitra support. Remove secrets first.")
            status("Press Ctrl+D on a new line to send, or Ctrl+C to cancel.")
        message = sys.stdin.read(limit + 1)
    else:
        with log.open(encoding="utf-8") as stream:
            message = stream.read(limit + 1)
    if len(message) > limit or not message.strip():
        raise ValueError("Send between 1 and 20,000 characters. Trim long logs to the relevant excerpt.")
    result = api("/v1/issue-reports", {"message": message.strip(), "page": f"/cli/{VERSION}"},
                 label="Sending feedback to Melitra support", timeout=30)
    if result.get("status") != "sent":
        raise RuntimeError("Melitra did not confirm receipt of your feedback.")
    status("Feedback sent to Melitra support.")


def onboard(parser):
    from .hosted_templates import first_run

    connection = first_run()
    if connection:
        integration_command(parser.parse_args(connection))


def main():
    argv = sys.argv[1:]
    parser, sub = build_parser(argv)
    args = parser.parse_args(argv)
    if args.command == "templates":
        from .hosted_templates import command
        try:
            command(args.name, args.prompt, args.json)
        except (OSError, ValueError, RuntimeError) as error:
            parser.exit(1, f"{error}\n")
        return
    if args.command == "build" and args.snapshot is not None:
        if (
            args.step not in ("sources", "vibe")
            or args.files
            or args.pr
            or args.commit
            or not args.snapshot
        ):
            parser.error("Use --snapshot ID with build sources or build vibe and no other sources.")
        if args.step == "vibe" and not (args.json or args.events):
            parser.error("Use --json or --events and --prompt for a snapshot Vibe check.")
    if args.command == "ask":
        if args.board is not None and args.name is not None:
            parser.error("Use --multiplayer separately from --multi.")
        if args.board is None and (args.synthesize is not None or args.max_credits):
            parser.error("Use --synthesize and --max-credits with --multiplayer.")
        if args.prompt is None and sys.stdin.isatty():
            parser.error(
                'Supply a question with melitra ask "Question" or start a session with melitra.'
            )
    if args.command == "session" and not sys.stdin.isatty():
        parser.error("Use melitra session in a terminal. Pipe a question to melitra ask.")
    if args.command == "help":
        return (sub.choices[args.topic] if args.topic else parser).print_help()
    if args.command == "use" and args.amp_name is not None and args.action != "access":
        parser.error("--name is only available with use access.")
    if args.command == "examples":
        if not args.template:
            print("melitra examples interactive > interactive.sh")
            print("melitra examples script > ask_multi.py")
            print("melitra examples pilot > pilot.txt")
            return
        from importlib.resources import files

        filename = {
            "interactive": "interactive.sh",
            "script": "ask_multi.py",
            "pilot": "pilot.txt",
        }[args.template]
        template = files("melitra").joinpath("templates").joinpath(filename)
        sys.stdout.write(fill(template.read_text(encoding="utf-8")))
        return
    if (
        getattr(args, "json", False)
        or getattr(args, "events", False)
        or getattr(args, "step", None) == "status"
    ):
        return script(args)
    if args.command == "build" and (
        args.pr
        or args.commit
        or args.preview_only
        or args.answers
        or args.prompt
        or args.max_credits
        or args.plugin
        or args.export
    ):
        parser.error("Use --json or --events with scripted build options.")
    try:
        if args.command == "submit-feedback":
            return submit_feedback(args.log)
        if args.command == "update":
            return update_command(args)
        if args.command in (None, "session") or (args.command == "ask" and not args.preview_only):
            notify_update()
        if not args.command:
            command = welcome()
            if not command:
                return
            args = parser.parse_args([command])
        if args.command == "logout":
            return logout()
        if args.command == "templates":
            authorize("login")
            return onboard(parser)
        if args.command == "session":
            return ask_command(args)
        if args.command == "sources":
            return sources_command(args)
        if args.command == "multiplayer":
            return multiplayer_command(args)
        if args.command == "history":
            return history_command(args)
        if args.command == "hook":
            return hook_command(args)
        if args.command in ("settings", "configs"):
            return settings_command(args)
        if args.command in ("connect", "disconnect"):
            return integration_command(args)
        if args.command == "list":
            if sys.stdin.isatty() and sys.stdout.isatty() and not installed_multis():
                authorize("login")
            entries = run("list")["multis"]
            for entry in entries:
                if entry.get("kind") == "template":
                    print(f'{entry["name"]} · hosted template · your credits')
                else:
                    print(f'{entry["name"]} ({entry["id"]})' if entry["name"] != entry["id"] else entry["id"])
            if not any(entry.get("kind") == "template" for entry in entries):
                status("To see pre-built Multis available to your account, run melitra login, then melitra templates.")
            if any(entry.get("kind") == "template" for entry in entries) and free_account():
                status('Free plan includes the pre-built Multis above. Ask one with melitra templates NAME "question".')
            return
        if args.command == "ask":
            if prepare_context(args):
                return
            if args.board is not None:
                run_board(
                    args.board,
                    args.prompt,
                    max_credits=args.max_credits,
                    synthesize=args.synthesize,
                    read_stdin=args.read_stdin,
                )
            else:
                ask_command(args)
            return
        if args.command == "use":
            use(args)
        elif args.command == "build":
            banner()
            if args.files and args.step != "sources":
                parser.error("Supply files with build sources.")
            build(args)
        else:
            if args.command == "login":
                login()
            authorize("login")
            status("✓ Signed in to Melitra")
            credits()
            if args.command == "login":
                if sys.stdin.isatty() and sys.stdout.isatty():
                    return onboard(parser)
                status("Run melitra list to see available Multis.")
    except (KeyboardInterrupt, EOFError):
        status("\nStopped.")
        raise SystemExit(130)
    except PlanRequired as error:
        status(f"✗ {error}")
        raise SystemExit(3)
    except (OSError, RuntimeError, ValueError, KeyError, BadZipFile) as error:
        status(f"✗ {error}")
        if args.command == "build" and not getattr(error, "upgrade_url", None):
            status("Check melitra credits before retrying a hosted call.")
        raise SystemExit(1)
