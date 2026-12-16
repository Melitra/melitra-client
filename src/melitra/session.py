"""Standalone conversations with opt-in local snapshots."""
import json
import sys
from pathlib import Path

from . import share, ui
from .discovery import select_multi
from .events import InputRequired
from .history import save_session
from .response_style import MAX_PROMPT_CHARS, style_prompt
from .terminal import status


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
    elif not sys.stdin.isatty():
        status("Use melitra ask --stdin to include piped input.")
    if not prompt.strip():
        raise InputRequired("Supply a question or pipe input on stdin.")
    if len(prompt) > MAX_PROMPT_CHARS:
        raise ValueError(f"Shorten the question and context to {MAX_PROMPT_CHARS:,} characters.")
    return prompt


def _credits(members):
    cost = sum(share.credit_cost(amp.identifier) for amp in members)
    return f"{cost} creator credit{'s' if cost != 1 else ''} per question"


def _participants(members):
    names = " + ".join(amp.name for amp in members)
    mode = "Multiplayer session" if len(members) > 1 else "Session"
    status(f"{names} · {mode} · {_credits(members)}")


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
            raise ValueError("Use /end to end the session or invite another Multi first.")
        members.remove(matches[0])
        status(f"{matches[0].name} left.")
    else:
        amp = select_multi(name)
        if any(member.identifier == amp.identifier for member in members):
            raise ValueError(f"{amp.name} is already in this session.")
        if len(members) >= MAX_MEMBERS:
            raise ValueError(f"A session supports up to {MAX_MEMBERS} Multis.")
        if history and not ui.confirm(
            f"Share prior turns with {amp.name} on the next question? Total {_credits([*members, amp])}."
        ):
            return
        members.append(amp)
        status(f"✓ {amp.name} joined.")
    _participants(members)


def _ask_participants(members, payload):
    from .multiplayer import ask_members

    if len(members) == 1:
        return share.ask(members[0].identifier, payload, show_cost=False)["response"]
    replies = []
    for row in ask_members(members, payload):
        if "error" in row:
            status(f"{row['name']} · {row['error']}")
        else:
            replies.append(f"{row['name']}\n{row['response']}")
    if replies:
        answer = "\n\n".join(replies)
        print(answer)
        return answer


def conversation_prompt(message, history):
    if not history:
        return message
    turns = [*history, {"role": "user", "content": message}]
    return "Continue this conversation and answer the latest user message.\n" + json.dumps(
        turns, ensure_ascii=False, separators=(",", ":")
    )


def run_session(amp, saved=None):
    from .chat_links import attach

    if saved and saved.identifier != amp.identifier:
        raise ValueError("Resume this session with its original Multi.")
    members = [amp]
    status(f"{amp.name} · Session")
    status("/invite NAME · /participants · /configs · /end")
    history = saved.turns.copy() if saved else []
    if saved:
        status(f"Resumed {saved.session_id} · {len(history) // 2} prior questions. Use /save to update it.")
    while True:
        try:
            message = ui.prompt("> ").strip()
        except (KeyboardInterrupt, EOFError):
            status("")
            return
        if not message:
            continue
        if message in ("/end", "/exit", "/quit"):
            return
        parts = message.split(maxsplit=1)
        if parts[0] in ("/invite", "/remove", "/participants"):
            try:
                _membership(members, parts[0], parts[1] if len(parts) > 1 else "", history)
            except (OSError, RuntimeError, ValueError) as error:
                status(f"✗ {error}")
            except (KeyboardInterrupt, EOFError):
                return
            continue
        if message.startswith("/") and message not in ("/configs", "/clear", "/save", "/save-as"):
            status("Unknown session command. Use /configs for help.")
            continue
        if message == "/configs":
            status("  ▾ Configs · Standalone · On request")
            status(f"    Folder {str(Path.cwd())!r} · No automatic file access")
            status(f"    Each active Multi receives your message and prior turns. Total {_credits(members)}.")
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
                primary = members[0]
                update = saved if message == "/save" and saved and saved.identifier == primary.identifier else None
                saved = save_session(primary.identifier, history, update)
                status(f"Saved locally. Resume {primary.name} with melitra session --resume {saved.session_id}")
            except (OSError, RuntimeError, ValueError) as error:
                status(f"✗ {error}")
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
            answer = _ask_participants(members, style_prompt(prompt, message))
        except (OSError, RuntimeError, ValueError) as error:
            status(f"✗ {error}")
            continue
        if answer:
            history.extend([user_turn, {"role": "assistant", "content": answer}])


def run_ask(identifier, prompt, as_json=False, *, read_stdin=False):
    question = _one_shot(prompt, read_stdin)
    return share.ask(identifier, style_prompt(question), as_json)
