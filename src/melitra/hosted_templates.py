"""Discover hosted Multis and invoke them with the signed-in caller's credits."""
import json
import os
import re
import shlex
import shutil
import sys
import uuid

from . import chat_links, client, ui
from .client import api, status
from .replies import reply_prompt, show_reply
from .session import _one_shot


def hosted_multis(*, allow_signed_out=False):
    if allow_signed_out:
        try:
            client.builder_grant(client.ROOT)
        except FileNotFoundError:
            return []
    catalog = api("/companion-amps", label="Listing hosted Multis")
    return [row for row in catalog["amps"] if row.get("available") and (
        row.get("kind") == "owned" or (row.get("kind") == "template" and row.get("published"))
    )]


def published_templates():
    return [row for row in hosted_multis() if row["kind"] == "template"]


def template_label(row):
    description = row.get("description")
    return f"{row['name']} — {description}" if description else row["name"]


def command(name, prompt, as_json, *, files=None, website_url=None):
    if files and (not name or not prompt):
        raise ValueError("Supply a template name and question with --file.")
    if name is not None and prompt is None:
        raise ValueError('Supply a question: melitra templates NAME "Question"')
    templates = hosted_multis()
    if name is None:
        if as_json:
            print(json.dumps({"templates": [{"name": row["name"], "revision_id": row["id"]} for row in templates]}))
        else:
            for row in templates:
                print(template_label(row))
            if not templates:
                status("No hosted Multis available.")
        return
    row = ask_template(templates, name, prompt, as_json, files=files, website_url=website_url)
    if row.get("kind") == "template" and not as_json and sys.stdin.isatty() and sys.stdout.isatty():
        selector = shlex.quote(name)
        status(f"Invite this Multi into Claude Code: melitra connect claude --template {selector}")
        status(f"Invite this Multi into Codex: melitra connect codex --template {selector}")


def first_run(show_balance):
    from .cli import ask_one_multi, project_wizard
    from .coding_session import continue_review

    ui.intro_progress(1)
    show_balance()
    print("Current folder · " + json.dumps(os.getcwd(), ensure_ascii=False))
    while True:
        choice = ui.guide_answer(ui.framed_choice("Which project would you like to review?",
            "Enter this folder · p change folder · a Ask without a project · /menu",
            "Which project would you like to review? Enter here, p for another folder, a to Ask without a project, or /menu: ")).casefold()
        if choice in ("a", "ask"):
            return ask_one_multi(signed_in=True)
        if choice in ("", "p"):
            break
    review = project_wizard(guided=True, choose_folder=choice == "p")
    if review == "/menu":
        raise ui.OpenMenu
    if review == "/ask":
        return ask_one_multi(signed_in=True)
    if review:
        ui.intro_progress(4)
        return continue_review(review, guided=True)


def ask_from_catalog(templates):
    if not templates:
        status("No published templates available for this account.")
        return
    status("Choose a pre-built Multi")
    choices = {str(i): row for i, row in enumerate(templates, start=1)}
    for number, row in choices.items():
        print(f"  {number}. {template_label(row)}")
    while True:
        choice = ui.guide_answer(ui.framed_choice("Multi number [1], or q to quit:", "Enter select · q quit"))
        if choice.lower() == "q":
            return
        selected = choices.get(choice or "1")
        if selected:
            break
        status(f"Choose a number from 1 to {len(templates)}, or q.")
    question = ui.guide_answer(ui.template_question(selected.get("suggested_prompt")))
    if not question:
        return
    if sys.stdout.isatty():
        print(("✓ Question · " + " ".join(question.split()))[:shutil.get_terminal_size().columns])
    ask_template(templates, selected["id"], question, False)
    return True


def choose_host(templates, *, guided=False, project_task=None):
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
                ui.intro_progress(5)
            return choose_team(hosts[choice], templates, guided=guided, project_task=project_task)
        status("Choose 1 for Claude Code or 2 for Codex.")


def find_template(templates, name):
    matches = [row for row in templates if name.casefold() == row["name"].casefold() or name == row["id"]]
    if len(matches) != 1 or not re.fullmatch(r"skill_[a-f0-9]{32}", matches[0]["id"]):
        raise ValueError("Choose an available template from melitra --list.")
    return matches[0]


def invoke_template(skill, name, question, *, timeout=450, attachment=None, website_url=None, published_template_only=True):
    return api(f"/companion-amps/{skill}/invoke", {
        "prompt": question, "request_id": uuid.uuid4().hex, "session_id": uuid.uuid4().hex,
        "published_template_only": published_template_only,
        **({"website_url": website_url} if website_url else {}), **({"attachment": attachment} if attachment else {}),
    }, label="Asking " + name, timeout=timeout)


def ask_template(templates, name, prompt, as_json, *, files=None, website_url=None):
    from .context import attach_files

    row = find_template(templates, name)
    message = _one_shot(prompt, False)
    context, attachment = attach_files(message if website_url else chat_links.attach(message), files or ())
    question = reply_prompt(context, message, as_json=as_json)
    status("This request uses one of your Melitra credits.")
    answer = invoke_template(row["id"], row["name"], question, attachment=attachment, website_url=website_url,
                             published_template_only=row.get("kind") != "owned")
    if as_json:
        print(json.dumps({**answer, "reviewer": {"name": row["name"], "revision_id": row["id"], "kind": row.get("kind", "template")}}))
    else:
        if sys.stdout.isatty():
            print("✓ Feedback ready")
        show_reply(answer["answer"])
    return {**row, "answer":answer["answer"]}
