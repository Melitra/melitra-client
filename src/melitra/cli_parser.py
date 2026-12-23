"""Argument parser and help text for the melitra executable."""

import argparse
from pathlib import Path

from .context import register_context
from .history import register_history
from .multi_names import SPONSORED_MULTI_NAME, TEMPLATE_COMMAND
from .host import HOSTS
from .integration import register_integration
from .multiplayer import register_board_ask, register_multiplayer
from .settings import register_settings
from .snapshots import register_sources
from .ui import STEPS
from .updates import VERSION, register_update

INTRO = (
    "A Multi is an AI agent shaped by a person's expertise and judgment. "
    "On first use, run melitra to sign in and choose a pre-built Multi. With a saved sign-in, melitra opens the main menu."
)
INSTALL = "Add a Multi with melitra use access --plugin FILE.zip or melitra use access --name NAME."
_FIRST = [
    ("melitra", "Open the guide, main menu, or installed Multi chat"),
    ("melitra project [PATH]", "Bring a project and select guided sources for a Multi"),
    ("melitra menu", "Ask one Multi, choose a session host, check credits, or revisit the guide"),
    ("melitra login", "Sign in with your Melitra account in the browser"),
    ("melitra list", "See pre-built, custom, and installed Multis"),
    (TEMPLATE_COMMAND, "Ask a pre-built Multi with your own credits"),
    ("melitra feedback", "Report a problem to Melitra support"),
]
_WIDTH = max(len(command) for command, _ in _FIRST) + 3
QUICK_START = (
    "First commands\n"
    + "".join(f"  {command:<{_WIDTH}}{text}\n" for command, text in _FIRST)
    + "\nIn the guide, press Tab to fill the suggested question or paste a multiline prompt. Enter sends.\n"
    + "Choose a local checkout, review your project and take its feedback into multiplayer with Claude Code or Codex.\n"
    + "Type /menu at any guide prompt to open the main menu. Use q at the catalog or empty Enter at the question, host or team prompt to finish.\n"
    + "In Claude Code, type start for the suggested task and /multi-replies to expand Why and How.\n"
    + "In Codex, edit the opening task and press Enter to launch. Each Multi reviews once per shared user turn.\n"
    + f"\nInside Claude Code, type ! {TEMPLATE_COMMAND} to see the answer directly."
)
EXAMPLES = f"""Examples
  melitra connect claude --plugin MyMultiTrial.zip
  claude
  melitra connect codex
  melitra settings participation manual --project
  melitra list
  melitra
  melitra ask "What should I prioritize?"
  melitra templates {SPONSORED_MULTI_NAME} "What would you cut?"
  melitra ask --diff --file AGENTS.md "Review this change" --preview-only
  melitra sources preview --project .
  melitra history
  melitra session --resume ID

Standalone chat sends your input to the hosted Multi when you ask.
Each follow-up includes earlier turns in this session. Published template calls use your Melitra credits.
Use melitra help use for setup or melitra help build to create a Multi."""


def build_parser(argv):
    parser = argparse.ArgumentParser(
        prog="melitra",
        description=INTRO + "\n\n" + QUICK_START,
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"melitra {VERSION}")
    if argv[:1] == ["--login"]:
        argv[0] = "login"
    if argv[:1] == ["--list"]:
        argv[0] = "list"
    if argv[:1] == ["--submit-feedback"]:
        argv[0] = "submit-feedback"
    sub = parser.add_subparsers(dest="command")
    session = sub.add_parser(
        "session",
        help="Start a session. Use /invite for a multiplayer session.",
        description="Start a Melitra-hosted chat. Paste multiline questions and press Enter to send.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Session commands
  /login          Sign in through your browser
  /get-started    Open the guided walkthrough
  /ask            Ask one Multi a separate question
  /open-assistant Open Claude Code or Codex with selected Multis
  /invite NAME[, NAME...]    Invite Multis, claude, or codex together
  /participants   Show active Multis and total creator credits per question
  /remove NAME    Remove a Multi from this session
  /configs        Show sharing details and settings
  /feedback       Report a problem to Melitra support and return to chat
  /save           Save locally or update a saved session
  /save-as        Save a new copy
  /clear          Clear the conversation and keep participants
  /end            End session

Resume with melitra session --resume ID. Only the first active Multi resumes.""",
    )
    selection = session.add_mutually_exclusive_group()
    selection.add_argument("--multi", "--amp", dest="name", metavar="NAME", help="Installed Multi name or ID")
    selection.add_argument("--resume", metavar="ID", help="Continue a saved session")
    question = sub.add_parser(
        "ask",
        help="Ask one question or pipe input for one answer",
        description="Supply a question or pipe input. For follow-ups, run melitra.",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    question.add_argument("prompt", nargs="?", help="Quoted question or - for standard input")
    question.add_argument("--multi", "--amp", dest="name", metavar="NAME", help="Installed Multi name or ID")
    question.add_argument(
        "--stdin",
        dest="read_stdin",
        action="store_true",
        help="Include piped context with your question",
    )
    register_context(question)
    register_board_ask(question)
    # Accept the earlier command without advertising it in help.
    index = 1 if argv[:1] == ["help"] else 0
    if argv[index : index + 1] == ["pedalboard"]:
        argv[index] = "multiplayer"
    if argv[index : index + 1] == ["multiplayer"]:
        register_multiplayer(sub)
    demo = sub.add_parser("demo", help="Play an offline CLI walkthrough")
    demo.add_argument("example", choices=["chowder"])
    project = sub.add_parser("project", help="Bring a project and choose sources for a Multi")
    project.add_argument("location", nargs="?", help="Local checkout (defaults to the current repository)")
    project.add_argument("--resume", metavar="ID", help="Reopen saved feedback without another paid review")
    project.add_argument("--preview-only", action="store_true", help="Show the selected paths without submitting files")
    register_sources(sub)
    register_update(sub)
    register_history(sub)
    sub.add_parser("get-started", help="Review a local project and hand the feedback to a coding assistant")
    sub.add_parser("menu", help="Ask one Multi, choose a session host, check credits, or revisit the guide")
    templates = sub.add_parser("templates", help="List hosted templates (melitra --list) or ask one using your credits")
    templates.add_argument("name", nargs="?", help="Published template name")
    templates.add_argument("prompt", nargs="?", help="Question, or - to read standard input")
    templates.add_argument("--file", action="append", type=Path, metavar="PATH", help="Attach a local review file")
    templates.add_argument("--website", help="Include this public design-system or code URL with the review")
    templates.add_argument("--json", action="store_true", help="Print the result as JSON")
    listing = sub.add_parser("list", help="List published templates, your custom Multis, and installed Multis (alias: --list)")
    register_settings(sub)
    register_integration(sub)
    feedback = sub.add_parser(
        "feedback", aliases=["submit-feedback"], help="Report a problem to Melitra support (also --submit-feedback)",
        description="After signing in, type or paste a report, pipe text, or supply --log FILE. "
                    "Press Ctrl+D on a new line to send interactive input or Ctrl+C to cancel. "
                    "Support receives the text you supply (up to 20,000 characters) and your CLI version.",
    )
    feedback.add_argument("--log", type=Path, metavar="FILE", help="Send the contents of a UTF-8 text file")
    hook = sub.add_parser("hook", help="Handle a coding agent prompt event on stdin")
    hook.add_argument("host", choices=HOSTS)
    hook.add_argument("--session-review", type=Path, help=argparse.SUPPRESS)
    hook.add_argument("--template", nargs=2, metavar=("REVISION", "NAME"))
    sub.add_parser("logout", help="Revoke this Builder sign-in and remove it from this device")
    sub.add_parser("login", help="Sign in with your browser (alias: --login)")
    sub.add_parser("credits", help="Check your Builder balance")
    examples = sub.add_parser("examples", help="Show interactive, Python and sample-question examples")
    examples.add_argument("template", nargs="?", choices=["interactive", "script", "pilot"])
    author = sub.add_parser("build", help="Create or resume a Multi", description=" → ".join(STEPS))
    author.add_argument(
        "step",
        nargs="?",
        choices=[
            "status",
            "list",
            "create",
            "resume",
            "sources",
            "interview",
            "vibe",
            "evals",
            "scorecard",
            "install-share",
            "share",
        ],
    )
    author.add_argument("name", nargs="?")
    author.add_argument("files", nargs="*")
    author.add_argument("--file", dest="extra_files", metavar="PATH", action="append", help="Select a Build source. Repeat for more files.")
    recipient = sub.add_parser("use", help="Access a shared Multi and send a request")
    recipient.add_argument("action", nargs="?", choices=["access", "request", "list", "forget"])
    recipient.add_argument("identifier", nargs="?")
    recipient.add_argument("prompt", nargs="?")
    recipient.add_argument("--file", dest="files", type=Path, action="append", default=[], help="Attach a file to a request. Repeat for more files.")
    recipient.add_argument("--plugin", type=Path)
    recipient.add_argument(
        "--name", dest="amp_name", metavar="NAME", help="Local display name for access"
    )
    recipient.epilog = INSTALL + " Paste tokens only at the hidden prompt. Then run melitra."
    help_command = sub.add_parser("help", help="Show help for a command")
    help_command.add_argument("topic", nargs="?", choices=list(sub.choices))
    for group in (question, listing, author, recipient, sub.choices["credits"]):
        group.add_argument(
            "--json", action="store_true", help="Run without prompts and return one JSON result"
        )
        group.add_argument(
            "--events",
            action="store_true",
            help="JSON result plus newline-delimited JSON events on stderr",
        )
    author.add_argument(
        "--snapshot", metavar="ID", help="Import a local snapshot into sources or test a Vibe check"
    )
    author.add_argument("--answers", help="Interview answer JSON file or - for stdin")
    author.add_argument("--prompt", help="Vibe check prompt or - for stdin")
    change = author.add_mutually_exclusive_group()
    change.add_argument("--pr", help="GitHub pull request URL for Vibe check")
    change.add_argument("--commit", help="GitHub commit URL for Vibe check")
    author.add_argument(
        "--preview-only",
        action="store_true",
        help="Return the assembled Vibe check without spending credits",
    )
    author.add_argument("--max-credits", type=int, default=0, help="Budget for this scripted step")
    author.add_argument("--plugin", type=Path, help="Studio plugin ZIP for Install & Share")
    author.add_argument("--export", type=Path, help="Write the shared token to a new file")
    return parser, sub
