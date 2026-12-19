"""Markdown presentation for interactive Multi replies."""
import os
import re
import shutil
import sys

from .events import scripted
from .response_style import MAX_PROMPT_CHARS, style_prompt

_QUOTE = re.compile(r"^(\s*)\\?> ?(.*)$")
_ESCAPED_TITLE = re.compile(r"^\\\*\\\*(\S(?:.*?\S)?)\\\*\\\*\s*$")
_SECTIONS = ("\n\n[Unless the user requests a different format, lead with a one-line "
             "recommendation. Use Markdown headings for Why, How, and Next steps.]")


def interactive():
    return not scripted() and sys.stdin.isatty() and sys.stdout.isatty() and os.getenv("TERM") != "dumb"


def reply_prompt(prompt, latest, *, as_json=False):
    if not as_json and interactive() and len(prompt) + len(_SECTIONS) <= MAX_PROMPT_CHARS:
        prompt += _SECTIONS
    return style_prompt(prompt, latest)


def normalize_quoted_titles(answer):
    lines = []
    fence = ""
    for line in answer.split("\n"):
        quote = _QUOTE.match(line)
        content = quote[2] if quote else line
        marker = re.match(r"^\s*(`{3,}|~{3,})", content)
        if marker:
            if not fence:
                fence = marker[1]
            elif marker[1].startswith(fence):
                fence = ""
        elif quote and not fence:
            title = _ESCAPED_TITLE.fullmatch(content)
            if title:
                line = quote[1] + "> **" + title[1] + "**"
            elif not content.strip() or re.fullmatch(r"\*\*.+\*\*\s*", content):
                line = quote[1] + ">" + (" " + content if content else "")
        lines.append(line)
    return "\n".join(lines)


def terminal_markdown(answer, columns, *, bold=True):
    """Lay out a Markdown reply for a plain terminal or coding-host viewport."""
    from rich.console import Console
    from rich.markdown import Markdown

    console = Console(width=max(20, min(columns - 8, 96)), color_system=None,
                      force_terminal=False, highlight=False)
    source = "".join(ch for ch in answer if ch in "\n\t" or 32 <= ord(ch) < 127 or ord(ch) >= 160)
    markdown = Markdown(source, hyperlinks=False)
    for token in markdown.parsed:
        for child in token.children or ():
            if child.type == "softbreak":
                child.type = "hardbreak"

    lines = []
    for segments in console.render_lines(markdown, pad=False):
        line = ""
        for text, style, control in segments:
            if control:
                continue
            if bold and style and style.bold and text.strip() not in ("", "•"):
                line += "\x1b[1m" + text + "\x1b[22m"
            else:
                line += text
        lines.append(line.rstrip())
    return "\n".join(lines).strip("\n")


def reply_parts(answer):
    """Split the published Markdown at disclosure headings, retaining each block in order."""
    parts = []
    label = None
    lines = []
    fence = ""
    for line in answer.splitlines():
        content = re.sub(r"^\s*> ?", "", line)
        marker = re.match(r"^\s*(`{3,}|~{3,})", content)
        if marker:
            if not fence:
                fence = marker[1]
            elif marker[1].startswith(fence):
                fence = ""
        heading = None if fence else re.match(
            r"^\s*(?:#{1,6}\s+)?(?:\*\*|__)?(Why|How)(?:\*\*|__)?"
            r"(?:\s*[:—–-]\s*(?:\*\*|__)?\s*|\s*$)(.*)$", content, re.I)
        boundary = not fence and label and (re.match(r"^---+\s*$", content) or
                    re.match(r"^(?:#{1,6}\s+|\*\*|__)?Next steps?\b", content, re.I))
        if heading or boundary:
            if lines or label:
                parts.append({"label": label, "body": "\n".join(lines).strip()})
            label = heading[1].capitalize() if heading else None
            lines = [heading[2]] if heading else [line]
        else:
            lines.append(content if label else line)
    if lines or label:
        parts.append({"label": label, "body": "\n".join(lines).strip()})
    return parts


def show_reply(answer):
    if not interactive():
        print(answer)
        return
    from rich.cells import cell_len

    parts = reply_parts(normalize_quoted_titles(answer))
    labels = list(dict.fromkeys(part["label"] for part in parts if part["label"]))
    controls = " · ".join(label[0].lower() + " = " + label for label in labels) + " · Enter to continue ❯ "
    opened = set()
    while True:
        columns, rows = shutil.get_terminal_size()
        blocks = []
        for part in parts:
            label = part["label"]
            if label:
                blocks.append(("▾ " if label in opened else "▸ ") + label)
                if label not in opened:
                    continue
            if part["body"]:
                blocks.append(terminal_markdown(part["body"], columns, bold="NO_COLOR" not in os.environ))
        frame = "\n\n".join(blocks)
        print(frame)
        if not labels:
            return
        try:
            key = input(controls).strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if key in ("", "q"):
            return
        for label in labels:
            if key in (label.lower(), label[0].lower()):
                opened.symmetric_difference_update([label])
                break
        plain = re.sub(r"\x1b\[\d+m", "", frame) + "\n" + controls + key
        width = max(1, columns)
        count = sum(max(1, (cell_len(line) + width - 1) // width) for line in plain.split("\n"))
        if count < rows:
            print(f"\x1b[{count}A\r\x1b[J", end="")
