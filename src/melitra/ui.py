import os
import random
import shutil
import sys
import time
from .events import InputRequired, scripted
from .cases import show_cases
from .terminal import GOLD, MINT, MUTED, PURPLE, enabled, meter, paint, status

STEPS = ("Add sources", "Interview", "Vibe check", "Evals", "View scorecard", "Install & Share")


INTRO_STEPS = ("Sign in to Melitra", "Choose your project", "Select a Multi and sources",
               "Review your project", "Choose a coding assistant", "Start multiplayer session with Multis")


def intro_progress(completed):
    total = len(INTRO_STEPS)
    bar = paint("■" * completed, MINT) + paint("□" * (total - completed), MUTED)
    status(f"\nGetting started  {bar}  {completed}/{total} complete")
    for index, step in enumerate(INTRO_STEPS):
        if index < completed:
            line = paint("✓", MINT) + " " + step
        elif index == completed:
            line = paint("› " + step, GOLD)
        else:
            line = paint("○ " + step, MUTED)
        status("  " + line)
    status("Type /menu at any guide prompt to open the main menu.")


class OpenMenu(Exception):
    """Leave the guide at the current prompt."""


def guide_answer(answer):
    answer = answer.strip()
    if answer.casefold() == "/menu":
        raise OpenMenu
    return answer


def heading(index):
    progress = " ".join(paint("●", MINT) if n < index else paint("◆", GOLD) if n == index
                        else paint("○", MUTED) for n in range(1,7))
    title = paint(f"{index}/6  {STEPS[index-1]}", GOLD)
    status(f"\n{progress}   {title}" if enabled() else title)


def prompt(message):
    if enabled() and sys.stdout.isatty():
        print(paint(message, PURPLE), end="", flush=True)
        return input()
    return input(message)


def message_prompt(label, suggestion=None, *, right_hint=None, footer=None):
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return prompt(label)

    from prompt_toolkit import prompt as editable_prompt
    from prompt_toolkit.key_binding import KeyBindings

    # The editor inserts a terminal's bracketed paste as one buffer edit.
    # A separate Enter accepts the buffer, including any pasted line breaks.
    if right_hint or footer:
        from prompt_toolkit.application.current import get_app

        def hint():
            if not right_hint or get_app().current_buffer.text:
                return []
            style = "fg:#ffe7a2" if enabled() else ""
            return [(style, right_hint)]

        return editable_prompt(label, rprompt=hint, bottom_toolbar=footer)
    if not suggestion:
        return editable_prompt(label)
    keys = KeyBindings()

    @keys.add("tab")
    def complete(event):
        buffer = event.current_buffer
        if buffer.document.is_cursor_at_the_end and suggestion.startswith(buffer.text):
            buffer.insert_text(suggestion[len(buffer.text):])

    return editable_prompt(label, key_bindings=keys, placeholder=[("class:auto-suggestion", suggestion)])


def framed_message(hint, footer, *, suggestion="", dock=False):
    if not (sys.stdin.isatty() and sys.stdout.isatty()) or os.getenv("TERM") == "dumb":
        return message_prompt(hint + " ", suggestion)
    from prompt_toolkit import PromptSession
    from prompt_toolkit.layout import HSplit, Window, FormattedTextControl
    from prompt_toolkit.key_binding import KeyBindings

    keys = KeyBindings()
    if suggestion:
        @keys.add("tab")
        def complete(event):
            buffer = event.current_buffer
            if buffer.document.is_cursor_at_the_end and suggestion.startswith(buffer.text):
                buffer.insert_text(suggestion[len(buffer.text):])

    muted = "fg:ansibrightblack" if enabled() else ""
    gold = "bold fg:#f8a31a" if enabled() else ""
    cols, rows = shutil.get_terminal_size()
    if dock and cols >= 56 and rows >= 12:
        # Reserve space before positioning, so an already full terminal scrolls
        # its last three lines into history instead of overwriting them.
        sys.stdout.write(f"\n\n\n\x1b[{rows - 3};1H")
        sys.stdout.flush()
    session = PromptSession(
        [(gold, "❯ ")],
        placeholder=[(muted, hint)], key_bindings=keys, erase_when_done=True,
        reserve_space_for_menu=0,
    )
    # Keep the lower rail next to the buffer even before a terminal reports
    # its cursor position. The standard bottom toolbar waits for that report.
    session.layout.container = HSplit([
        Window(height=1, char="─", style=muted),
        session.layout.container,
        Window(height=1, char="─", style=muted),
        Window(FormattedTextControl([(muted, footer)]), dont_extend_height=True, wrap_lines=True),
    ])
    return session.prompt()


def framed_choice(hint, footer, fallback=None, *, dock=False):
    if os.isatty(0) and sys.stdout.isatty() and os.getenv("TERM") != "dumb":
        return framed_message(hint, footer, dock=dock)
    return prompt(fallback or hint + " ")


def template_question(suggestion, *, session=False):
    if not session and sys.stdin.isatty() and sys.stdout.isatty() and os.getenv("TERM") != "dumb":
        footer = ("Tab use suggestion · " if suggestion else "") + "Enter send (1 credit) · empty Enter finish"
        return framed_message(suggestion or "Ask your Multi a question", footer, suggestion=suggestion or "")
    if not suggestion or not (sys.stdin.isatty() and sys.stdout.isatty()):
        return message_prompt("Opening task, or Enter to finish: " if session else
                              "Ask a question (1 credit), or press Enter to finish: ")
    print("Type your task or press Tab to use the suggestion." if session else
          "Type a question or press Tab to use the suggestion.")
    print("Enter starts the session. Leave empty to finish." if session else
          "Enter sends (1 credit). Leave empty to finish.")
    return message_prompt("❯ ", suggestion)


def confirm(message):
    if scripted():
        raise InputRequired(message)
    return prompt(message + " [y/N] ").strip().lower() in ("y", "yes")


def edit(label, draft="", optional=False):
    if scripted():
        raise InputRequired(label)
    print(paint(label, GOLD) if sys.stdout.isatty() else label)
    try:
        import readline
    except ImportError:
        readline = None
    while True:
        if draft and readline and sys.stdin.isatty() and "\n" not in draft:
            readline.set_startup_hook(lambda: readline.insert_text(draft))
            try:
                answer = prompt("❯ ").strip()
            finally:
                readline.set_startup_hook()
        else:
            if draft:
                print(draft)
            answer = prompt("Enter to keep, or type a replacement ❯ " if draft else "❯ ").strip() or draft
        if answer or optional:
            return answer
        print("Please enter an answer.")


def confetti():
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ or os.getenv("TERM") == "dumb":
        return
    cols, rows = shutil.get_terminal_size()
    height = min(8, rows - 4)
    if height < 3 or cols < 20:
        return
    colors = ("255;194;68", "220;135;89", "99;182;148", "169;148;223")
    particles = [(random.random(), random.uniform(-.07,.07), random.random()*.65,
                  random.uniform(1.7,2.5), colors[i%4]) for i in range(72)]
    print("\n"*height + f"\033[{height}A\033[?25l", end="")
    try:
        start = time.monotonic()
        while (t := time.monotonic()-start) < 3.2:
            screen = [[" "]*(cols-1) for _ in range(height)]
            for x, drift, delay, duration, color in particles:
                fraction = (t-delay)/duration
                if 0 <= fraction < 1:
                    column = int((x+drift*fraction)*(cols-1)) % (cols-1)
                    glyph = "◆•╱▪"[int(12*fraction)%4]
                    screen[int(height*fraction)][column] = f"\033[38;2;{color}m{glyph}\033[0m"
            print("\n".join("".join(row) for row in screen), end=f"\r\033[{height-1}A", flush=True)
            time.sleep(.05)
    finally:
        print("\033[0m\033[?25h\033[J", end="", flush=True)


def scorecard(record, data):
    card = data["scorecard"]
    cases = card["cases"]
    color = enabled() and sys.stdout.isatty()
    totals = {key:sum(c.get("winner") == key for c in cases) for key in ("amp","vanilla","tie")}
    wins = totals["amp"]
    judged = sum(totals.values())
    print(data["name"])
    title = f"With the Multi won {wins/judged:.0%}" if judged else "Awaiting results"
    print(paint(title, GOLD) if color else title)
    baseline = "Claude without the Multi" if card.get("baselineFamily") == "claude" else "Without the Multi"
    labels = {"amp":"With the Multi", "vanilla":baseline, "tie":"No difference"}
    columns = min(76, shutil.get_terminal_size().columns - 2)
    label_width = max(map(len, labels.values()))
    if judged:
        for key, label in labels.items():
            count = totals[key]
            value = f"{count} of {judged}"
            space = columns - label_width - len(value) - 4
            if not color:
                print(f"{label:<{label_width}}  {value}")
                continue
            tone = GOLD if key == "amp" else MUTED
            if space < 14:
                print(label.ljust(max(len(label)+1,columns-len(value))) + value)
                print(meter(count, judged, columns, tone))
            else:
                print(f"{label:<{label_width}}  {meter(count, judged, space, tone)}  {value}")
    if judged < len(cases):
        print(f"{judged} of {len(cases)} cases judged")
    keys = {c.get("id") or c.get("title") for c in cases}
    won = (data.get("stage") == "scorecard" and data.get("status") in ("done","waiting")
           and not data.get("archived") and card.get("baselineFamily") == "claude"
           and len(keys) == len(cases) == 5 and all(keys) and wins >= 3
           and all(c.get("winner") in ("amp","vanilla","tie") for c in cases))
    if won:
        confetti()
        print("★ Your Multi won against Claude!")
        receipt = record.get("scorecard_reward") or {}
        if (receipt.get("session_id") == data["buildId"] and receipt.get("credits") == 5
                and receipt.get("workspace_id",record["workspace_id"]) == record["workspace_id"]):
            print("You unlocked 5 extra credits! Your account cap still applies.")
        elif record.get("scorecard_status_pending"):
            print("Checking bonus eligibility in Studio.")
    show_cases(cases)
    return f"My Multi won {wins} of {judged} comparisons" + (" against Claude." if card.get("baselineFamily") == "claude" else ".")
