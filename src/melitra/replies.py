"""Markdown presentation for interactive Multi replies."""
import os
import re
import shutil
import sys

from .events import scripted
from .terminal import GOLD, MINT, PURPLE, paint
from .response_style import MAX_PROMPT_CHARS, style_prompt

_QUOTE = re.compile(r"^(\s*)\\?> ?(.*)$")
_ESCAPED_TITLE = re.compile(r"^\\\*\\\*(\S(?:.*?\S)?)\\\*\\\*\s*$")
_SECTIONS = ("\n\n[Unless the user requests a different format, lead with a one-line "
             "recommendation. Use Markdown headings for Why, How, and Next steps. Group open questions under Questions for you and background under Supporting notes when needed.]")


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


def terminal_markdown(answer, columns, *, bold=True, headings=False):
    """Lay out a Markdown reply for a plain terminal or coding-host viewport."""
    from rich.console import Console
    from rich.markdown import Markdown

    from rich.theme import Theme
    theme = Theme({f"markdown.h{i}": "bold #f8a31a" for i in range(1,7)}) if headings else None
    console = Console(theme=theme, width=max(20, min(columns - 8, 96)), color_system=None,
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
            if headings and style and style.color and style.color.name == "#f8a31a":
                text = paint(text, GOLD)
            if bold and style and style.bold and text.strip() not in ("", "•"):
                line += "\x1b[1m" + text + "\x1b[22m"
            else:
                line += text
        lines.append(line.rstrip())
    return "\n".join(lines).strip("\n")


def reply_parts(answer, display=False):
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
            r"^\s*(?:[-*+]\s+)?(?:#{1,6}\s+)?(?:\*\*|__)?(Why(?: it matters)?|How(?: to (?:fix|implement)(?: it)?)?|Next steps?)(?:\s+(?:this|for|to)\s+[A-Za-z][\w ]{0,24}?|\s+(?:today|now))?(?:\*\*|__)?"
            r"(?:\s*[:—–-]\s*(?:\*\*|__)?\s*|\s*$)(.*)$", content, re.I)
        if display and not heading and not fence:
            heading = re.match(r"^\s*(?:#{1,6}\s+)?(?:\*\*|__)?(Questions for you|Design questions|Supporting notes|What I can infer from the case file)(?:\*\*|__)?[:：]?\s*$", content, re.I)
        boundary = not fence and label and (re.match(r"^---+\s*$", content) or
                    re.match(r"^\s*(?:#{1,6}\s+|(?:\*\*|__).+(?:\*\*|__)\s*$)", content))
        if heading or boundary:
            if lines or label:
                parts.append({"label": label, "body": "\n".join(lines).strip()})
            label = heading[1].capitalize() if heading else None
            if label and label.startswith(("Why", "How")):
                label = label[:3]
            if label and label.startswith("Next"):
                label = "Next steps" if display else None
            if label in ("Design questions", "Questions for you"):
                label = "Questions for you"
            if label == "What i can infer from the case file":
                label = "Supporting notes"
            lines = [heading[2] if heading.lastindex == 2 else ""] if heading and label else [line]
        else:
            lines.append(content if label else line)
    if lines or label:
        parts.append({"label": label, "body": "\n".join(lines).strip()})
    if display:
        # The feedback reads first, then open questions, supporting notes and Next steps last.
        parts.sort(key=lambda p: {"Questions for you": 1, "Supporting notes": 2, "Next steps": 3}.get(p["label"], 0))
    steps = [p["body"] for p in parts if p["label"] == "Next steps"]
    if display and steps:
        body = "\n".join(step if re.search(r"^\s*(?:[-*+]\s|\d+[.)]\s|~~~|`{3})", step, re.M)
                         else re.sub(r"^(\S.*)", r"- \1", step, flags=re.M) for step in steps)
        return [*[p for p in parts if p["label"] != "Next steps"], {"label":"Next steps","body":body}]
    return parts


def show_reply(answer):
    if not interactive():
        print(answer)
        return
    from rich.cells import cell_len

    parts = reply_parts(normalize_quoted_titles(answer), display=True)
    labels = [part["label"] for part in parts if part["label"] in ("Why", "How", "Supporting notes")]
    controls = " · ".join(f"{i} = {label}" for i,label in enumerate(labels,1)) + " · Enter to continue ❯ "
    opened = set()
    while True:
        columns, rows = shutil.get_terminal_size()
        divider = "─" * max(2, min(48, columns - 1))
        blocks = []
        index = 0
        for part in parts:
            label = part["label"]
            if label in ("Next steps", "Questions for you"):
                blocks.append(paint(label, MINT))
            elif label:
                index += 1
                blocks.append(paint(("▾ " if index in opened else "▸ ") + f"{label} [{index}]", PURPLE))
                if index not in opened:
                    continue
            if part["body"]:
                blocks.append(terminal_markdown(part["body"], columns, bold="NO_COLOR" not in os.environ, headings=True))
        frame = "\n\n".join(blocks)
        print(frame)
        if not labels:
            return
        try:
            # A divider sets the controls apart from the reply, so they read as instructions.
            key = input("\n" + divider + "\n" + controls).strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if key in ("", "q"):
            return
        for i,label in enumerate(labels,1):
            if key in (str(i), label.lower(), label[0].lower()):
                opened.symmetric_difference_update([i])
                break
        plain = re.sub(r"\x1b\[\d+m", "", frame) + "\n\n" + divider + "\n" + controls + key
        width = max(1, columns)
        count = sum(max(1, (cell_len(line) + width - 1) // width) for line in plain.split("\n"))
        if count < rows:
            print(f"\x1b[{count}A\r\x1b[J", end="")
