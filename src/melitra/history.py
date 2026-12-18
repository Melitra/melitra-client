"""User-requested local session snapshots, separate from credentials and host events."""
import json
import os
import re
import secrets
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone

from . import share
from .discovery import installed_multis
from .terminal import status


@dataclass(frozen=True)
class SavedSession:
    session_id: str
    identifier: str
    turns: list[dict[str, str]]
    revision: int


@contextmanager
def _database():
    path = share.ROOT / "history.sqlite3"
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"Expected a regular history file at {path}.")
    if os.name == "posix" and path.stat().st_mode & 0o077:
        raise ValueError(f"Restrict access to {path} with chmod 600 before using history.")
    try:
        connection = sqlite3.connect(path, timeout=2)
        try:
            with connection:
                connection.execute("PRAGMA secure_delete=ON")
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS sessions (
                        id TEXT PRIMARY KEY, amp TEXT, turns TEXT,
                        questions INTEGER, updated TEXT, revision INTEGER
                    )
                """)
                yield connection
        finally:
            connection.close()
    except sqlite3.Error as exc:
        raise RuntimeError(f"Cannot access local history in {path}.") from exc


def _check_session(session_id):
    if not re.fullmatch(r"[0-9a-f]{16}", session_id):
        raise ValueError("Use a saved session ID from melitra history list.")
    if not (share.ROOT / "history.sqlite3").exists():
        raise ValueError("No saved sessions. Use /save during melitra session.")


def _valid_participant(identifier):
    return isinstance(identifier, str) and (identifier in ("claude", "codex") or
        re.fullmatch(r"template/skill_[0-9a-f]{32}", identifier) or share.ID_PATTERN.fullmatch(identifier))


def load_session(session_id):
    _check_session(session_id)
    with _database() as connection:
        row = connection.execute(
            "SELECT amp, turns, revision FROM sessions WHERE id = ?", (session_id,)
        ).fetchone()
    if row is None:
        raise ValueError("Session not found. Run melitra history list.")
    identifier, data, revision = row
    if not _valid_participant(identifier):
        raise ValueError("Invalid saved Multi ID.")
    if not isinstance(data, str) or not isinstance(revision, int):
        raise ValueError("Invalid saved session.")
    try:
        turns = json.loads(data)
    except (ValueError, RecursionError):
        raise ValueError("Invalid saved session.") from None
    if not isinstance(turns, list) or not turns or len(turns) % 2:
        raise ValueError("Incomplete saved session.")
    for index, turn in enumerate(turns):
        role = "assistant" if index % 2 else "user"
        if (not isinstance(turn, dict) or turn.keys() != {"role", "content"}
                or turn["role"] != role or not isinstance(turn["content"], str)):
            raise ValueError("Invalid saved session.")
    return SavedSession(session_id, identifier, turns, revision)


def save_session(identifier, turns, saved=None):
    if not _valid_participant(identifier):
        raise ValueError("Invalid session participant.")
    if not turns:
        raise ValueError("Ask a question before saving.")
    if saved and saved.identifier != identifier:
        raise ValueError("Resume this session with its original Multi.")
    share.ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = share.ROOT / "history.sqlite3"
    try:
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    except FileExistsError:
        pass
    data = json.dumps(turns)
    updated = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _database() as connection:
        if saved:
            result = connection.execute(
                """UPDATE sessions SET turns=?, questions=?, updated=?, revision=revision+1
                   WHERE id=? AND amp=? AND revision=?""",
                (data, len(turns) // 2, updated, saved.session_id, identifier, saved.revision),
            )
            if not result.rowcount:
                raise ValueError("This session changed or was deleted elsewhere. Use /save-as to save a new copy.")
            return SavedSession(saved.session_id, identifier, turns.copy(), saved.revision + 1)
        session_id = secrets.token_hex(8)
        connection.execute(
            "INSERT INTO sessions VALUES (?, ?, ?, ?, ?, 1)",
            (session_id, identifier, data, len(turns) // 2, updated),
        )
        return SavedSession(session_id, identifier, turns.copy(), 1)


def register_history(sub):
    parser = sub.add_parser("history", help="List, show or delete locally saved sessions")
    actions = parser.add_subparsers(dest="action")
    actions.add_parser("list", help="List saved sessions without showing their messages")
    for action, help_text in (("show", "Print a saved session"), ("delete", "Delete a saved session locally")):
        actions.add_parser(action, help=help_text).add_argument("session_id", metavar="ID")


def history_command(args):
    if args.action == "delete":
        _check_session(args.session_id)
        with _database() as connection:
            result = connection.execute("DELETE FROM sessions WHERE id=?", (args.session_id,))
            if not result.rowcount:
                raise ValueError("Session not found. Run melitra history list.")
        status(f"Deleted local session {args.session_id}.")
        return
    names = {amp.identifier: amp.name for amp in installed_multis()}
    if args.action == "show":
        saved = load_session(args.session_id)
        name = names.get(saved.identifier, saved.identifier)
        for turn in saved.turns:
            speaker = "You" if turn["role"] == "user" else name
            content = "".join(char for char in turn["content"] if char.isprintable() or char in "\n\t")
            print(f"{speaker}  {content}")
        return
    rows = []
    if (share.ROOT / "history.sqlite3").exists():
        with _database() as connection:
            rows = connection.execute(
                "SELECT id, updated, amp, questions FROM sessions ORDER BY updated DESC, rowid DESC"
            ).fetchall()
    if not rows:
        status("No saved sessions. Use /save during melitra session.")
    for session_id, updated, identifier, questions in rows:
        print(f"{session_id}  {updated}  {names.get(identifier, identifier)}  {questions} Q&A")
