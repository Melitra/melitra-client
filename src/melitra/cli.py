"""Melitra terminal client."""

import json
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import BadZipFile

from . import client, ui
from .automation import run
from .builder import Build, authorize, paid_plan, require_paid_plan, workspace
from .cli_parser import INSTALL, INTRO, QUICK_START, build_parser
from .client import PlanRequired, api, credits, login, logout, status
from .context import attach_files, prepare_context
from .discovery import forget_multi, installed_multis, select_multi
from .events import InputRequired
from .feedback import submit_feedback
from .history import history_command, load_session
from .host import hook_command
from .hosted_templates import ask_from_catalog, choose_host, first_run, published_templates, template_label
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
from .terminal import banner, session_banner
from .ui import confirm, edit
from .updates import notify_update, update_command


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
        if (client.ROOT / "builder-token").is_file():
            return "menu"
        if amps:
            return "session"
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


def intro_balance():
    try:
        credits()
    except (OSError, RuntimeError, ValueError, KeyError):
        status("Credit balance unavailable. Run melitra credits to check again.")


def ask_one_multi(*, signed_in=False):
    installed = installed_multis()
    if installed:
        print("  1. Browse pre-built Multis")
        for number, multi in enumerate(installed, start=2):
            print(f"  {number}. {multi.name} (installed)")
        while True:
            choice = ui.guide_answer(ui.prompt("Choose a Multi [1], or /menu: "))
            if choice in ("", "1"):
                break
            selected = next((multi for n, multi in enumerate(installed, 2) if choice == str(n)), None)
            if selected:
                question = ui.guide_answer(ui.message_prompt("Your question, or /menu: "))
                if question:
                    run_ask(selected.identifier, question)
                return
    if not signed_in:
        authorize("login")
    if ask_from_catalog(published_templates()):
        intro_balance()


def open_assistant():
    authorize("login")
    return choose_host(published_templates())


def interactive_menu(*, guide=False, signed_in=False, in_session=False):
    while True:
        try:
            saved = (client.ROOT / "builder-token").is_file()
            screen = "Getting started" if guide else "Main menu"
            session_banner(screen + " · " + ("Saved sign-in" if saved else "Sign-in needed"))
            if guide:
                guide = False
                if not signed_in:
                    ui.intro_progress(0)
                    if not saved:
                        status("Sign-in opens in your browser.")
                        while True:
                            answer = ui.guide_answer(ui.framed_choice("Press Enter to sign in, /menu for options, or q to quit:", "Enter sign in · q quit · /menu", dock=True))
                            if not answer:
                                break
                            if answer.lower() == "q":
                                return
                    authorize("login")
                return first_run(intro_balance)
            print("  1  Getting started"
                  "\n  2  Ask a Multi"
                  "\n  3  Use Multi with my project"
                  "\n  4  Multiplayer session with Multis and coding assistants"
                  "\n  5  Check credits"
                  "\n  q  Quit\n")
            choice = ui.framed_choice("Choose an option:", "1–5 select · q quit", dock=True).strip().lower()
            if choice in ("", "q"):
                return
            if choice == "1":
                guide = True
            elif choice == "2":
                ask_one_multi()
            elif choice == "3":
                review = project_wizard(guided=True)
                if review == "/ask":
                    return ask_one_multi()
                if review == "/menu":
                    continue
                if review:
                    from .coding_session import continue_review
                    return continue_review(review)
                return
            elif choice == "4":
                print("  1  Work in Claude Code or Codex with your Multis\n  2  Chat in Melitra and invite participants")
                host = ui.guide_answer(ui.prompt("Choose a session [1], or /menu: "))
                if host in ("", "1"):
                    return open_assistant()
                if host == "2":
                    return None if in_session else run_session(None)
                status("Choose a listed session.")
            elif choice == "5":
                authorize("login")
                intro_balance()
            else:
                status("Choose 1 through 5, or q to quit.")
        except ui.OpenMenu:
            continue


def ask_command(args):
    if args.command == "session" and args.resume is not None:
        saved = load_session(args.resume)
        from .session_guests import participant
        return run_session(participant(saved.identifier), saved)
    selector = args.name if args.name is not None else effective_settings(Path.cwd()).amp
    if args.command == "session" and selector and selector.startswith("template/"):
        from .session_guests import participant
        return run_session(participant(selector))
    if args.command == "session" and not selector and not installed_multis():
        return run_session(None)
    amp = select_multi(selector, interactive=sys.stdin.isatty() and sys.stdout.isatty())
    if args.command == "session":
        return run_session(amp)
    status(f"Asking {amp.name}")
    status(f"Standalone · On request only · Folder {str(Path.cwd())!r}")
    status("The hosted Multi receives your input. Project files are never read automatically.")
    run_ask(amp.identifier, args.prompt, read_stdin=args.read_stdin, website=args.website, attachment=getattr(args, "attachment", None))


def use(args):
    if args.files and args.action != "request":
        raise ValueError("Use --file with use request.")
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
        if args.files:
            question = sys.stdin.read() if prompt == "-" else prompt
            prompt, attachment = attach_files(question, args.files)
            ask(args.identifier, prompt, args.json, attachment=attachment)
        else:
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


def wizard_node():
    node = shutil.which("node")
    if node:
        version = subprocess.run([node, "--version"], capture_output=True, text=True)
        major = version.stdout.strip().removeprefix("v").split(".")[0]
        if version.returncode == 0 and major.isdigit() and int(major) >= 22:
            return node
    message = "The project wizard needs Node.js 22 or newer."
    url = "https://nodejs.org/en/download"
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise ValueError(f"{message} Install it from {url} and retry.")
    status(message)
    brew = shutil.which("brew")
    if brew:
        result = subprocess.run([brew, "--prefix", "node@22"], capture_output=True, text=True)
        brew_node = Path(result.stdout.strip()) / "bin" / "node" if result.returncode == 0 else None
        if brew_node and brew_node.is_file():
            return str(brew_node)
        if confirm("Install Node.js 22 with Homebrew and continue?"):
            if subprocess.run([brew, "install", "node@22"]).returncode:
                raise ValueError(f"Homebrew could not install Node.js. Visit {url} and retry.")
            prefix = subprocess.check_output([brew, "--prefix", "node@22"], text=True).strip()
            return str(Path(prefix) / "bin" / "node")
    else:
        status(url)
        if confirm("Open the official Node.js download page?"):
            import webbrowser
            webbrowser.open(url)
    status("Run melitra project from your checkout when Node.js is ready.")
    return None


def project_wizard(location=None, preview=False, *, guided=False, choose_folder=False, resume=None):
    from tempfile import TemporaryDirectory
    node = wizard_node()
    if not node:
        return
    package = Path(__file__).resolve().parent
    # Import this exact client when the wizard launches a command in the selected checkout.
    entry = "import sys; sys.path.insert(0, sys.argv.pop(1)); from melitra.cli import main; main()"
    script = str(package / "templates" / "project-wizard.cjs")
    with TemporaryDirectory() as folder:
        result_file = Path(folder) / "review.json"
        mode = "choose-folder" if choose_folder else "guide" if guided else "preview" if preview else "run"
        result = subprocess.run([node, script, resume or location or "", "resume" if resume else mode,
                                 str(result_file), sys.executable, "-I", "-c", entry, str(package.parent)])
        if result.returncode:
            raise SystemExit(result.returncode)
        if result_file.exists():
            review = json.loads(result_file.read_text(encoding="utf-8"))
            if guided:
                return review
            from .coding_session import continue_review
            if continue_review(review) is False:
                raise SystemExit(1)


def main():
    argv = sys.argv[1:]
    parser, sub = build_parser(argv)
    if argv[:1] == ["templates"]:
        args = sub.choices["templates"].parse_intermixed_args(argv[1:])
        from .hosted_templates import command
        try:
            if args.website is not None and (not args.name or not args.website.strip()):
                raise ValueError("Supply a template name and a website URL.")
            command(args.name, args.prompt or ("Review this website." if args.website else None), args.json, files=args.file, website_url=args.website)
        except (OSError, ValueError, RuntimeError) as error:
            parser.exit(1, f"{error}\n")
        return
    args = parser.parse_args(argv)
    if args.command == "build":
        args.files.extend(vars(args).pop("extra_files") or [])
        if args.step == "resume":
            if not args.name or args.json or args.events or args.files:
                parser.error("Use melitra build resume NAME in a terminal.")
            args.step = None
    if args.command == "demo":
        try:
            node = wizard_node()
            if node:
                demo_path = Path(__file__).parent / "templates" / "chowder-demo.cjs"
                raise SystemExit(subprocess.call([node, str(demo_path)]))
        except (OSError, ValueError) as error:
            parser.exit(1, f"{error}\n")
        return
    if args.command == "project":
        try:
            if args.resume is not None:
                if not args.resume or args.location or args.preview_only:
                    parser.error("Use melitra project --resume ID on its own.")
                return project_wizard(resume=args.resume)
            return project_wizard(args.location, args.preview_only)
        except KeyboardInterrupt:
            parser.exit(130, "\nStopped.\n")
        except (ValueError, OSError) as error:
            parser.exit(1, f"{error}\n")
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
        if args.website and args.prompt is None and not args.read_stdin:
            args.prompt = "Review this website."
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
        if args.command in ("feedback", "submit-feedback"):
            return submit_feedback(args.log)
        if args.command == "update":
            return update_command(args)
        if not args.command:
            command = welcome()
            if not command:
                return
            args = parser.parse_args([command])
        if args.command == "logout":
            return logout()
        if args.command in ("templates", "menu", "get-started"):
            notify_update(menu=args.command)
            return interactive_menu(guide=args.command != "menu")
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
                    print(f'{template_label(entry)} · hosted template · your credits')
                elif entry.get("kind") == "owned":
                    print(f'{template_label(entry)} · your custom Multi · your credits')
                else:
                    print(f'{entry["name"]} ({entry["id"]})' if entry["name"] != entry["id"] else entry["id"])
            if not any(entry.get("kind") in ("owned", "template") for entry in entries):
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
                    attachment=getattr(args, "attachment", None),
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
            if args.command == "login" and sys.stdin.isatty() and sys.stdout.isatty():
                return interactive_menu(guide=True, signed_in=True)
            credits()
            if args.command == "login":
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
