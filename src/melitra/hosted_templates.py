"""Discover published revisions and invoke them with the signed-in caller's credits."""
import json
import re
import shlex
import shutil
import uuid

from . import client, ui
from .client import api, status
from .response_style import style_prompt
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


def command(name, prompt, as_json):
    if name is not None and prompt is None:
        raise ValueError('Supply a question: melitra templates NAME "Question"')
    templates = published_templates()
    if name is None:
        if as_json:
            print(json.dumps({"templates": [{"name": row["name"], "revision_id": row["id"]} for row in templates]}))
        else:
            for row in templates:
                print(row["name"])
            if not templates:
                status("No published templates available.")
        return
    ask_template(templates, name, prompt, as_json)


def first_run():
    templates = published_templates()
    if not templates:
        status("No published templates available for this account.")
        return
    status("Choose a pre-built Multi")
    choices = {str(i): row for i, row in enumerate(templates, start=1)}
    for number, row in choices.items():
        print(f"  {number}. {row['name']}")
    while True:
        choice = ui.prompt("Multi number [1], or q to quit: ").strip()
        if choice.lower() == "q":
            return
        selected = choices.get(choice or "1")
        if selected:
            break
        status(f"Choose a number from 1 to {len(templates)}, or q.")
    executable = shlex.quote(shutil.which("melitra") or "melitra")
    invocation = f'{executable} templates {shlex.quote(selected["name"])} "Your question"'
    status(f"In an open Claude Code session, type: ! {invocation}")
    question = ui.prompt("Ask here (1 credit), or press Enter to finish: ").strip()
    if question:
        ask_template(templates, selected["id"], question, False)


def ask_template(templates, name, prompt, as_json):
    matches = [row for row in templates if name.casefold() == row["name"].casefold() or name == row["id"]]
    if len(matches) != 1 or not re.fullmatch(r"skill_[a-f0-9]{32}", matches[0]["id"]):
        raise ValueError("Choose an available template from melitra --list.")
    skill = matches[0]["id"]
    question = style_prompt(_one_shot(prompt, False))
    status("This request uses one of your Melitra credits.")
    answer = api(f"/companion-amps/{skill}/invoke", {
        "prompt": question, "request_id": uuid.uuid4().hex, "session_id": uuid.uuid4().hex,
        "published_template_only": True,
    }, label="Asking " + matches[0]["name"])
    print(json.dumps(answer) if as_json else answer["answer"])
