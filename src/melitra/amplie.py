"""The shared pixel-art Amplie for session banners and loading frames."""
import math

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
    width = max(map(len, SESSION_BEE))
    for top, bottom in zip(SESSION_BEE[::2], SESSION_BEE[1::2]):
        line = []
        for upper, lower in zip(top.ljust(width), bottom.ljust(width)):
            if not color:
                line.append((" ", "▄", "▀", "█")[2 * (upper in "wh") + (lower in "wh")])
            elif upper == lower == " ":
                line.append(" ")
            elif upper == " ":
                line.append(f"\033[38;2;{BEE_COLORS[lower]}m▄\033[0m")
            else:
                background = f";48;2;{BEE_COLORS[lower]}" if lower != " " else ""
                line.append(f"\033[38;2;{BEE_COLORS[upper]}{background}m▀\033[0m")
        yield "".join(line)


WIDTH = max(map(len, SESSION_BEE))
HEIGHT = len(SESSION_BEE) // 2


def flight(tick, width, color):
    travel = min(8, max(0, width - WIDTH))
    left = (width - WIDTH - travel) // 2 + round(travel * (1 - math.cos(math.pi * tick / 24)) / 2)
    return [" " * left + row for row in session_bee(color)]
