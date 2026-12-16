"""Discover published revisions and invoke them with the signed-in caller's credits."""
import json
import re
import uuid

from . import chat_links, client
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
    matches = [row for row in templates if name.casefold() == row["name"].casefold() or name == row["id"]]
    if len(matches) != 1 or not re.fullmatch(r"skill_[a-f0-9]{32}", matches[0]["id"]):
        raise ValueError("Choose an available template from melitra --list.")
    skill = matches[0]["id"]
    message = _one_shot(prompt, False)
    question = style_prompt(chat_links.attach(message), message)
    status("This request uses one of your Melitra credits.")
    answer = api(f"/companion-amps/{skill}/invoke", {
        "prompt": question, "request_id": uuid.uuid4().hex, "session_id": uuid.uuid4().hex,
        "published_template_only": True,
    }, label="Asking " + matches[0]["name"])
    print(json.dumps(answer) if as_json else answer["answer"])
