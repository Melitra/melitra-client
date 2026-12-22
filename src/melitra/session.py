"""Standalone conversations with opt-in local snapshots."""
import json
import os
import subprocess
import sys
from pathlib import Path

from . import client, share, ui, session_guests
from .events import InputRequired
from .feedback import send_feedback
from .history import save_session
from .response_style import MAX_PROMPT_CHARS
from .replies import reply_prompt, show_reply
from .terminal import participant_reply, session_banner, status


def _one_shot(prompt, read_stdin):
    if prompt is None or prompt == "-" or read_stdin:
        if sys.stdin.isatty():
            raise InputRequired("Supply a question or pipe input on stdin.")
        context = sys.stdin.read(MAX_PROMPT_CHARS + 1)
        if prompt is None or prompt == "-":
            prompt = context
        elif context.strip():
            prompt = f"{prompt}\n\nContext from stdin:\n{context}"
        else:
            raise InputRequired("Pipe nonempty context on stdin.")
    elif not sys.stdin.isatty() and os.environ.get("MELITRA_PROJECT_REVIEW") != "1":
        status("Use melitra ask --stdin to include piped input.")
    if not prompt.strip():
        raise InputRequired("Supply a question or pipe input on stdin.")
    if len(prompt) > MAX_PROMPT_CHARS:
        raise ValueError(f"Shorten the question and context to {MAX_PROMPT_CHARS:,} characters.")
    return prompt


def _credits(members):
    templates = sum(amp.identifier.startswith("template/") for amp in members)
    hosted = [amp for amp in members if amp.identifier in session_guests.HOST_NAMES]
    cost = sum(share.credit_cost(amp.identifier) for amp in members
               if amp not in hosted and not amp.identifier.startswith("template/"))
    parts = []
    if cost:
        parts.append(f"{cost} creator credit{'s' if cost != 1 else ''} per question")
    if templates:
        parts.append(f"{templates} of your Melitra credits per question")
    if hosted:
        parts.append("coding assistant usage billed by its provider")
    return " · ".join(parts) or "no participants"



def _participants(members):
    names = " + ".join(amp.name for amp in members)
    mode = "Multiplayer session" if len(members) > 1 else "Session"
    status(f"{names} · {mode} · {_credits(members)}" if members else "No participants. Use /invite NAME to begin.")


def _membership(members, command, name, history):
    from .multiplayer import MAX_MEMBERS

    if command == "/participants":
        for amp in members:
            status(amp.label)
        _participants(members)
        return
    if not name:
        raise ValueError(f"Use {command} NAME or {command} ID.")
    if command == "/remove":
        matches = [amp for amp in members if name.casefold() in (amp.name.casefold(), amp.identifier)]
        if len(matches) != 1:
            raise ValueError("Use a participant ID from /participants.")
        if len(members) == 1:
            raise ValueError("Use /end to end the session or invite another participant first.")
        members.remove(matches[0])
        status(f"{matches[0].name} left.")
    else:
        names = [name]
        if "," in name and not any(m.matches(name.casefold()) for m in session_guests.installed_multis()):
            names = [part.strip() for part in name.split(",")]
        if not all(names):
            raise ValueError("Separate participant names with commas.")
        if len(members) + len(names) > MAX_MEMBERS:
            raise ValueError(f"A session supports up to {MAX_MEMBERS} participants.")
        host_names = {"claude", "claude code", "codex"}
        if sum(m.identifier in session_guests.HOST_NAMES for m in members) + sum(
            part.casefold() in host_names for part in names
        ) > 1:
            raise ValueError("Choose one coding assistant per session: Claude Code or Codex.")
        additions = [session_guests.participant(part) for part in names]
        identifiers = {amp.identifier for amp in members}
        for amp in additions:
            if amp.identifier in identifiers:
                raise ValueError(f"{amp.name} is already in this session or invitation.")
            identifiers.add(amp.identifier)
        joined = " + ".join(amp.name for amp in additions)
        needs_confirmation = history or len(additions) > 1 or any(
            amp.identifier in session_guests.HOST_NAMES or amp.identifier.startswith("template/") for amp in additions)
        if needs_confirmation and not ui.confirm(
            f"Share this conversation with {joined} on each question? Total {_credits(members + additions)}."
        ):
            return
        members.extend(additions)
        status(f"✓ {joined} joined.")
    _participants(members)


def _ask_participants(members, payload):
    from .multiplayer import ask_members

    guests = [amp for amp in members if amp.identifier in session_guests.HOST_NAMES or amp.identifier.startswith("template/")]
    if guests:
        answers = []
        installed = [amp for amp in members if amp not in guests]
        if installed:
            try:
                answer = _ask_participants(installed, payload)
                if answer:
                    answers.append(participant_reply(installed[0].name, answer) if len(installed) == 1 else answer)
            except (OSError, ValueError, RuntimeError) as error:
                status(str(error))
        for guest in sorted(guests, key=lambda amp: amp.identifier in session_guests.HOST_NAMES):
            question = payload
            if answers and guest.identifier in session_guests.HOST_NAMES:
                question += "\nOther participants on this turn:\n" + "\n\n".join(answers)
            try:
                answer = participant_reply(guest.name, session_guests.reply(guest, question))
                answers.append(answer)
                show_reply(answer)
            except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as error:
                status(f"{guest.name}: {error}")
        return "\n\n".join(answers)
    if len(members) == 1:
        return share.ask(members[0].identifier, payload, show_cost=False)["response"]
    replies = []
    for row in ask_members(members, payload):
        if "error" in row:
            status(f"{row['name']} · {row['error']}")
        else:
            replies.append(participant_reply(row["name"], row["response"]))
    if replies:
        answer = "\n\n".join(replies)
        show_reply(answer)
        return answer


def conversation_prompt(message, history):
    if not history:
        return message
    turns = [*history, {"role": "user", "content": message}]
    return "Continue this conversation and answer the latest user message.\n" + json.dumps(
        turns, ensure_ascii=False, separators=(",", ":")
    )


def session_balance():
    try:
        remaining = client.api("/v1/studio/credits", label="Checking credits", timeout=3)["remaining"]
        return f"{remaining} credit{'s' if remaining != 1 else ''} left"
    except client.SessionExpired:
        return "Sign in to see credits"
    except (OSError, RuntimeError, KeyError, ValueError, TypeError):
        return "Credit balance unavailable"


def run_session(amp, saved=None, *, initial_turns=()):
    from . import cli
    from .chat_links import attach

    if saved and saved.identifier != amp.identifier:
        raise ValueError("Resume this session with its original Multi.")
    members = [amp] if amp else []
    balance = session_balance()
    folder = Path.cwd().name or "/"
    folder = folder if folder.isprintable() else ascii(folder)
    session_banner(balance)
    if amp:
        status(f"{amp.name} · Session")
    history = saved.turns.copy() if saved else list(initial_turns)
    if saved:
        status(f"Resumed {saved.session_id} · {len(history) // 2} prior questions. Use /save to update it.")
    while True:
        try:
            footer = f"Melitra Multi · {folder} · {balance}"
            first_hint = "/login" if balance == "Sign in to see credits" else "/get-started"
            hints = first_hint + "  ·  /ask  ·  /invite  ·  /open-assistant"
            message = ui.message_prompt("> ", right_hint=hints, footer=footer).strip()
        except (KeyboardInterrupt, EOFError):
            status("")
            return
        if not message:
            continue
        if message in ("/end", "/exit", "/quit"):
            return
        if message in ("/login", "/get-started", "/ask", "/open-assistant"):
            try:
                if message == "/login":
                    client.login()
                elif message == "/get-started":
                    cli.interactive_menu(guide=True, in_session=True)
                elif message == "/ask":
                    cli.ask_one_multi()
                else:
                    cli.open_assistant()
            except ui.OpenMenu:
                cli.interactive_menu(in_session=True)
            except (OSError, RuntimeError, ValueError) as error:
                status(f"✗ {error}")
            except (KeyboardInterrupt, EOFError):
                status("Returning to chat.")
            balance = session_balance()
            continue
        if message == "/feedback":
            status("Report a problem to Melitra support. Include only text you want to share.")
            try:
                report = ui.message_prompt("Feedback (Enter sends, empty cancels)> ", footer=footer)
                if report.strip():
                    send_feedback(report)
            except (KeyboardInterrupt, EOFError):
                status("Feedback cancelled.")
            except (OSError, RuntimeError, ValueError) as error:
                status(f"✗ {error}")
            continue
        parts = message.split(maxsplit=1)
        if "\n" not in message and parts[0] in ("/invite", "/remove", "/participants"):
            try:
                name = parts[1] if len(parts) > 1 else ""
                if message == "/invite":
                    name = ui.message_prompt("Invite Multis by name, claude, or codex (Enter cancels)> ").strip()
                    if not name:
                        continue
                _membership(members, parts[0], name, history)
            except (OSError, RuntimeError, ValueError) as error:
                status(f"✗ {error}")
            except (KeyboardInterrupt, EOFError):
                return
            continue
        if "\n" not in message and message.startswith("/") and message not in ("/configs", "/clear", "/save", "/save-as"):
            status("Unknown session command. Use /configs for help.")
            continue
        if message == "/configs":
            status("  ▾ Configs · Standalone · On request")
            status(f"    Folder {str(Path.cwd())!r} · No automatic file access")
            status(f"    Each active Multi receives your message and prior turns. Total {_credits(members)}.")
            status("    /login · /get-started · /ask · /open-assistant")
            status("    /invite NAME · /remove NAME · /participants")
            status("    /save saves locally · /clear starts fresh · /end  End session")
            status("    Run melitra configs in your shell for coding agent settings.")
            continue
        if message == "/clear":
            saved = None
            history.clear()
            status("Conversation cleared.")
            continue

        if message in ("/save", "/save-as"):
            try:
                if not members:
                    raise ValueError("Invite a participant first.")
                primary = members[0]
                update = saved if message == "/save" and saved and saved.identifier == primary.identifier else None
                saved = save_session(primary.identifier, history, update)
                status(f"Saved locally. Resume {primary.name} with melitra session --resume {saved.session_id}")
            except (OSError, RuntimeError, ValueError) as error:
                status(f"✗ {error}")
            continue

        if not members:
            status("Use /invite NAME, /invite claude, or /invite codex first.")
            continue
        try:
            content = attach(message)
        except (RuntimeError, ValueError, OSError) as error:
            status(f"✗ {error}")
            continue
        user_turn = {"role": "user", "content": content}
        # Shared Amp endpoints accept a single prompt. Match Studio's turn format.
        prompt = conversation_prompt(content, history)
        if len(prompt) > MAX_PROMPT_CHARS:
            status(f"Conversation exceeds {MAX_PROMPT_CHARS:,} characters. Shorten your message or use /clear.")
            continue
        try:
            answer = _ask_participants(members, reply_prompt(prompt, message))
        except (OSError, RuntimeError, ValueError) as error:
            status(f"✗ {error}")
            continue
        finally:
            if any(member.identifier.startswith("template/") for member in members):
                balance = session_balance()
        if answer:
            history.extend([user_turn, {"role": "assistant", "content": answer}])


def run_ask(identifier, prompt, as_json=False, *, read_stdin=False, website=None, attachment=None):
    question = _one_shot(prompt, read_stdin)
    options = {"attachment": attachment} if attachment else {}
    if website:
        options["website"] = website
    return share.ask(identifier, reply_prompt(question, question, as_json=as_json), as_json, **options)
