"""Discover published revisions and invoke them with the signed-in caller's credits."""
import json
import re
import shlex
import sys
import uuid

from . import chat_links, client, ui
from .client import api, status
from .replies import reply_prompt, show_reply
from .session import _one_shot


def published_templates(*, allow_signed_out=False):
    if allow_signed_out:
        try:
            client.builder_grant(client.ROOT)
        except FileNotFoundError:
            return []
    catalog = api("/companion-amps", label="Listing published templates")
    return [row for row in catalog["amps"] if row.get("kind") == "template"
            and row.get("published") and row.get("available")]


def template_label(row):
    description = row.get("description")
    return f"{row['name']} — {description}" if description else row["name"]


def command(name, prompt, as_json, *, website=None):
    if name is not None and prompt is None:
        raise ValueError('Supply a question: melitra templates NAME "Question"')
    templates = published_templates()
    if name is None:
        if as_json:
            print(json.dumps({"templates": [{"name": row["name"], "revision_id": row["id"]} for row in templates]}))
        else:
            for row in templates:
                print(template_label(row))
            if not templates:
                status("No published templates available.")
        return
    ask_template(templates, name, prompt, as_json, **({"website": website} if website else {}))
    if not as_json and sys.stdin.isatty() and sys.stdout.isatty():
        selector = shlex.quote(name)
        status(f"Invite this Multi into Claude Code: melitra connect claude --template {selector}")
        status(f"Invite this Multi into Codex: melitra connect codex --template {selector}")


def first_run(show_balance):
    ui.intro_progress(1)
    show_balance()
    templates = published_templates()
    if not ask_from_catalog(templates, guided=True):
        return
    ui.intro_progress(3)
    show_balance()
    return choose_host(templates, guided=True)


def ask_from_catalog(templates, *, guided=False):
    if not templates:
        status("No published templates available for this account.")
        return
    status("Choose a pre-built Multi")
    choices = {str(i): row for i, row in enumerate(templates, start=1)}
    for number, row in choices.items():
        print(f"  {number}. {template_label(row)}")
    while True:
        choice = ui.guide_answer(ui.prompt("Multi number [1], or q to quit: "))
        if choice.lower() == "q":
            return
        selected = choices.get(choice or "1")
        if selected:
            break
        status(f"Choose a number from 1 to {len(templates)}, or q.")
    if guided:
        ui.intro_progress(2)
    question = ui.guide_answer(ui.template_question(selected.get("suggested_prompt")))
    if not question:
        return
    ask_template(templates, selected["id"], question, False)
    return True


def choose_host(templates, *, guided=False):
    print("Choose one coding assistant to host your multiplayer session")
    print("  1. Claude Code")
    print("  2. Codex")
    while True:
        choice = ui.guide_answer(ui.prompt("Choose a host, /menu, or press Enter to finish: ")).lower()
        if not choice:
            return
        hosts = {"1": "claude", "claude": "claude", "2": "codex", "codex": "codex"}
        if choice in hosts:
            from .coding_session import choose_team
            if guided:
                ui.intro_progress(4)
            return choose_team(hosts[choice], templates, guided=guided)
        status("Choose 1 for Claude Code or 2 for Codex.")


def find_template(templates, name):
    matches = [row for row in templates if name.casefold() == row["name"].casefold() or name == row["id"]]
    if len(matches) != 1 or not re.fullmatch(r"skill_[a-f0-9]{32}", matches[0]["id"]):
        raise ValueError("Choose an available template from melitra --list.")
    return matches[0]


def invoke_template(skill, name, question, *, timeout=450, website=None):
    return api(f"/companion-amps/{skill}/invoke", {
        "prompt": question, "request_id": uuid.uuid4().hex, "session_id": uuid.uuid4().hex,
        "published_template_only": True, **({"website_url": website} if website else {}),
    }, label="Asking " + name, timeout=timeout)


def ask_template(templates, name, prompt, as_json, *, website=None):
    row = find_template(templates, name)
    message = _one_shot(prompt, False)
    question = reply_prompt(message if website else chat_links.attach(message), message, as_json=as_json)
    status("This request uses one of your Melitra credits.")
    answer = invoke_template(row["id"], row["name"], question, **({"website": website} if website else {}))
    if as_json:
        print(json.dumps(answer))
    else:
        show_reply(answer["answer"])
