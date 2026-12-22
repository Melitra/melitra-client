"""The shared pixel-art Amplie for session banners and loading frames."""
import math
import os

# Studio Amplie in the ready pose: twin antennae, side wings, visor and round mouth.
SESSION_BEE = (
    "        hh       hh",
    "        hh       hh",
    "          d     d",
    "          d     d",
    "         hhhhhhhhh",
    "       hhhhhhhhhhhhh",
    " www  hhhhhhhhhhhhhhh  www",
    "wwwwwhhhhhdddddddhhhhhwwwww",
    " wwwwhhhhdwwwwwwwdhhhhwwww",
    "  wwwhhhdwwdwwwdwwdhhhwww",
    "   wwhhhdwdwdwdwdwdhhhww",
    "     hhhhdwwwwwwwdhhhh",
    "     hhhhhdddddddhhhhh",
    "     hhhhhhhhhhhhhhhhh",
    "      hhhhhhhdhhhhhhh",
    "      hhhhhhdddhhhhhh",
    "       hhhhhhdhhhhhh",
    "        hhhhhhhhhhh",
    "          hhhhhhh",
    "",
)
BEE_COLORS = {"w": "255;231;162", "h": "248;175;42", "d": "137;88;35"}


def session_bee(color):
    term = os.environ.get("TERM", "").lower()
    if os.environ.get("COLORTERM", "").lower() in ("truecolor", "24bit") or term.endswith("-direct"):
        foreground = {k: "38;2;" + rgb for k, rgb in BEE_COLORS.items()}
        background = {k: "48;2;" + rgb for k, rgb in BEE_COLORS.items()}
    elif "256color" in term or os.environ.get("TERM_PROGRAM") == "Apple_Terminal":
        indexes = {"w": "223", "h": "214", "d": "94"}
        foreground = {k: "38;5;" + index for k, index in indexes.items()}
        background = {k: "48;5;" + index for k, index in indexes.items()}
    else:
        foreground = {"w": "97", "h": "93", "d": "33"}
        background = {"w": "107", "h": "103", "d": "43"}
    width = max(map(len, SESSION_BEE))
    for top, bottom in zip(SESSION_BEE[::2], SESSION_BEE[1::2]):
        line = []
        for upper, lower in zip(top.ljust(width), bottom.ljust(width)):
            if not color:
                line.append((" ", "▄", "▀", "█")[2 * (upper in "wh") + (lower in "wh")])
            elif upper == lower == " ":
                line.append(" ")
            elif upper == " ":
                line.append(f"\033[{foreground[lower]}m▄\033[0m")
            else:
                lower_code = ";" + background[lower] if lower != " " else ""
                line.append(f"\033[{foreground[upper]}{lower_code}m▀\033[0m")
        yield "".join(line)


WIDTH = max(map(len, SESSION_BEE))
HEIGHT = len(SESSION_BEE) // 2


def flight(tick, width, color):
    travel = min(8, max(0, width - WIDTH))
    left = (width - WIDTH - travel) // 2 + round(travel * (1 - math.cos(math.pi * tick / 24)) / 2)
    return [" " * left + row for row in session_bee(color)]
