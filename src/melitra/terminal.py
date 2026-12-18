"""Terminal presentation. Keep redirected output free of control sequences."""
import os
import shutil
import sys
import threading
import time
from contextlib import contextmanager

from .amplie import flight
from .events import scripted

# Studio design-system tokens, dark theme.
GOLD = "38;2;248;163;26"
MINT = "38;2;61;219;160"
PURPLE = "38;2;175;135;255"
RED = "38;2;255;95;95"
MUTED = "38;2;180;180;180"
TRACK = "38;2;70;70;70"

def enabled():
    return not scripted() and sys.stderr.isatty() and os.getenv("TERM") != "dumb" and "NO_COLOR" not in os.environ


def paint(text, tone):
    return f"\033[{tone}m{text}\033[0m" if enabled() else text


def meter(value, total, width, tone=GOLD, projected=0):
    """Draw completed and proposed amounts against the same scale."""
    if total <= 0 or width <= 0:
        return ""
    filled = round(width * min(total, max(0, value)) / total)
    end = max(filled, round(width * min(total, value + projected) / total))
    return "".join(paint("━" * length, color) for length, color in (
        (filled, tone), (end - filled, PURPLE), (width - end, TRACK)
    ) if length)


def status(message):
    if scripted():
        return
    tone = MINT if message.startswith("✓") else RED if message.startswith("✗") else ""
    print(paint(message, tone) if tone else message, file=sys.stderr, flush=True)


def welcome_banner():
    art = """███   ███  ██   ██  ██      ████████  ██████
████ ████  ██   ██  ██         ██       ██
██ ███ ██  ██   ██  ██         ██       ██
██  █  ██  ██   ██  ██         ██       ██
██     ██  ██   ██  ██         ██       ██
██     ██  ██   ██  ██         ██       ██
██     ██   █████   ██████     ██     ██████"""
    if shutil.get_terminal_size().columns < len(art.splitlines()[0]):
        art = "MULTI"
    status(paint(art, GOLD))
    status("")


def banner():
    if not enabled():
        return
    status(paint("Melitra Multi Builder", GOLD))
    status("")


def loading_frame(label, seconds, tick, width, tall):
    rows = []
    if tall:
        rows = [paint(row, GOLD) for row in flight(tick,width)]
    timer = f"  {seconds}s" if width >= 24 else ""
    title = label[:width-len(timer)]
    indent = max(0,(width-len(title)-len(timer))//2) if tall else 0
    rows.append(" "*indent + paint(title, GOLD) + paint(timer,MUTED))
    return rows


@contextmanager
def working(label):
    if scripted():
        yield
        return
    label = " ".join(label.split())
    if not enabled():
        status(f"… {label}")
        yield
        return
    done = threading.Event()
    started = time.monotonic()

    def spin():
        tick = 0
        previous = 0
        while not done.wait(.08):
            cols, lines = shutil.get_terminal_size()
            elapsed = time.monotonic()-started
            tall = cols >= 25 and lines >= 12 and elapsed >= .4
            rows = loading_frame(label,int(elapsed),tick,max(1,cols-2),tall)
            if previous and previous != len(rows):
                print("\r\033[J", end="", file=sys.stderr)
            frame = "\r" + "\r\n".join("\033[2K"+row for row in rows)
            if len(rows)>1:
                frame += f"\033[{len(rows)-1}A"
                tick += 1
            print(frame+"\r", end="", file=sys.stderr, flush=True)
            previous = len(rows)

    thread = threading.Thread(target=spin, daemon=True)
    thread.start()
    try:
        yield
    finally:
        done.set()
        thread.join()
        print("\r\033[J", end="", file=sys.stderr, flush=True)
    if time.monotonic()-started >= .5:
        status("✓ " + ("Progress saved" if label == "Saving progress" else label))


def participant_reply(name, answer):
    """Speaker block used in standalone and coding-host multiplayer transcripts."""
    return f"{name}\n{answer}"
