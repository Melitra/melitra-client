"""Review interview drafts alongside their source material and prior results."""
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

from .terminal import GOLD, MINT, enabled, paint
from .ui import prompt


def edit_text(question, answer, *, source=False):
    editor = os.getenv("VISUAL") or os.getenv("EDITOR") or "vi"
    with tempfile.TemporaryDirectory(prefix="melitra-") as folder:
        path = Path(folder) / ("source.md" if source else "answer.md")
        path.write_text(answer if answer.endswith("\n") else answer + "\n", encoding="utf-8")
        env = dict(os.environ, MELITRA_QUESTION=question)
        result = subprocess.run([*shlex.split(editor), str(path)], env=env)
        if result.returncode:
            return answer.removesuffix("\n")
        return path.read_text(encoding="utf-8").removesuffix("\n")


def interview_questions(questions, answers, *, panel_available):
    width = max(20, min(72, shutil.get_terminal_size().columns - 2))
    cursor = 0
    editing = None
    while cursor < len(questions):
        index = cursor if editing is None else editing
        q = questions[index]
        key = q["id"]
        topic = key.replace("_", " ").replace("-", " ").upper()
        position = f"{index + 1}/{len(questions)} · {topic}"
        print("\n" + "─" * width + "\n" + paint("◆ " + position, GOLD))
        print(q["question"])
        draft = answers.get(key, "")
        if draft:
            print(draft)
        commands = "/back · /answers · /cancel" + (" · /panel" if panel_available else "")
        if sys.stdin.isatty():
            commands += " · /edit"
        print(commands)
        value = prompt("Enter to keep, or replace ❯ " if draft else "❯ ").strip()
        if value == "/cancel":
            return None
        if value == "/panel" and panel_available:
            return "panel"
        if value == "/back":
            if editing is not None:
                editing = None
            elif cursor:
                editing = cursor - 1
            continue
        if value == "/answers":
            if cursor == 0:
                print("No answers confirmed yet.")
                continue
            print(paint("ANSWERS", GOLD))
            for n, previous in enumerate(questions[:cursor], 1):
                summary = textwrap.shorten(answers[previous["id"]], width=max(12, width // 2), placeholder="…")
                print(f"{n}. {previous['id']} — {summary or 'Skipped'}")
            while True:
                choice = prompt("Number to edit · Enter to return ❯ ").strip()
                if not choice:
                    break
                if choice.isascii() and choice.isdecimal() and len(choice) < 8 and 1 <= int(choice) <= cursor:
                    editing = int(choice) - 1
                    break
            continue
        if value == "/edit" and sys.stdin.isatty():
            value = edit_text(q["question"], draft).strip()
        else:
            value = value or draft
        if not value and key != "personality":
            print("Please enter an answer.")
            continue
        if key == "personality" and len(value) > 2000:
            print("Personality limit is 2,000 characters.")
            continue
        answers[key] = value
        print(paint(textwrap.shorten(f"✓ {position} — {value or 'Skipped'}", width=width, placeholder="…"), MINT))
        if editing is None:
            cursor += 1
        editing = None
    return answers


def review(questions, answers, data, balance, *, load_source=None, changes=None, sources_only=False):
    try:
        import curses
    except ImportError:
        curses = None
    panel_available = bool(curses and enabled() and sys.stdin.isatty() and sys.stdout.isatty())
    if not sources_only:
        result = interview_questions(questions, answers, panel_available=panel_available)
        if result != "panel":
            return result
    elif not panel_available:
        return answers

    def panel(screen):
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        if curses.has_colors():
            palette = (214, 249, 141) if curses.COLORS >= 256 else (curses.COLOR_YELLOW,curses.COLOR_WHITE,curses.COLOR_MAGENTA)
            for i, color in enumerate(palette,1):
                curses.init_pair(i, color, curses.COLOR_BLACK)
        gold, muted, purple = [curses.color_pair(i) if curses.has_colors() else curses.A_BOLD for i in range(1,4)]
        sources = [(s["title"], data.get("web",{}).get("lore",{}).get(s.get("artifactId"),s.get("state",""))) for s in data["sources"]]
        results = [(c.get("title","Case"), c.get("winner","")+" · "+c.get("reason","")) for c in (data.get("scorecard") or {}).get("cases",[])]
        results += [(p.get("prompt","Vibe check"),p.get("answer","")) for p in data.get("previews",[])]
        active = int(sources_only)
        selected = [0,0,0]
        offset = 0
        message = ""
        while True:
            screen.erase()
            height,width = screen.getmaxyx()

            def draw(y,x,text,style=0,limit=None):
                if 0 <= y < height and 0 <= x < width-1:
                    try:
                        screen.addnstr(y,x," ".join(text.splitlines()),min(limit or width,width-x-1),style)
                    except curses.error:
                        pass

            tabs = [[(q["question"],answers[q["id"]]) for q in questions],sources,results]
            rows = tabs[active] or [("Nothing saved yet","")]
            index = selected[active]
            title,body = rows[index]
            draw(0,1, "MULTI  /  "+data["name"],gold|curses.A_BOLD)
            draw(1,1,f"{balance['used']} used · {balance['remaining']} left · editing is free",purple)
            x = 1
            for i,label in enumerate(("1 Answers","2 Sources","3 Results")):
                draw(3,x,label,curses.A_REVERSE if active==i else muted)
                x += len(label)+2
            split = min(37,width//3) if width >= 74 else 0
            if split:
                first = max(0,index-max(1,height-10))
                for n in range(first,min(len(rows),first+max(1,height-8))):
                    draw(5+n-first,1,f"{n+1}  {rows[n][0]}",curses.A_REVERSE if n==index else 0,split-2)
                for y in range(5,height-3):
                    draw(y,split,"│",muted)
            size = max(1,width-split-4)
            lines = textwrap.wrap(f"{index+1}/{len(rows)}  {title}",size)
            content = [(line,gold) for line in lines] + [("",0)]
            for paragraph in (body or "No saved text").splitlines():
                content.extend((line,0) for line in textwrap.wrap(paragraph,size) or [""])
            window = max(1,height-8)
            offset = min(offset,max(0,len(content)-window))
            for y,(line,style) in enumerate(content[offset:offset+window],5):
                draw(y,split+2,line,style)
            draw(height-3,1,message or "Tab switch · j/k select · PgUp/Dn scroll",muted)
            editable = active == 1 or (active == 0 and not sources_only)
            hint = "e edit · s save · q cancel" if editable else "2 sources · s save · q cancel"
            draw(height-2,1,hint,purple)
            screen.refresh()
            key = screen.getch()
            message = ""
            if key in (ord("q"),27):
                return None
            if key == ord("s"):
                if sources_only or changes:
                    return answers
                for n,q in enumerate(questions):
                    answer = answers[q["id"]]
                    if (q["id"] != "personality" and not answer.strip()) or (q["id"]=="personality" and len(answer)>2000):
                        active,selected[0],offset = 0,n,0
                        message = "Enter an answer" if not answer else "Personality limit is 2,000 characters"
                        break
                else:
                    return answers
            elif key in (9,49,50,51):
                active = (active+1)%3 if key==9 else key-49
            elif key in (ord("j"),curses.KEY_DOWN,ord("k"),curses.KEY_UP):
                delta = 1 if key in (ord("j"),curses.KEY_DOWN) else -1
                selected[active] = (index+delta)%len(rows)
            elif key in (curses.KEY_NPAGE,curses.KEY_PPAGE):
                offset = max(0,offset+(window if key==curses.KEY_NPAGE else -window))
                continue
            elif key in (ord("e"),10,13) and editable:
                if active == 1 and (not sources or not load_source):
                    message = "No source available"
                    continue
                curses.def_prog_mode()
                curses.endwin()
                try:
                    if active == 1:
                        original = load_source(data["sources"][index])
                        text = edit_text(title,changes.get(index,original),source=True)
                        if not text.strip():
                            message = "Empty edit discarded"
                            continue
                        if text != original.removesuffix("\n"):
                            changes[index] = text
                        else:
                            changes.pop(index,None)
                        sources[index] = (title,text)
                    else:
                        answers[questions[index]["id"]] = edit_text(title,body).strip()
                finally:
                    curses.reset_prog_mode()
                    screen.clear()
                message = "Draft · s saves changes · q discards"
            offset = 0

    return curses.wrapper(panel)
