"""Non-interactive commands shared by the Python API and the executable."""
import json
import sys
from pathlib import Path

from .response_style import style_prompt
from . import builder, client, share
from .discovery import forget_multi, installed_multis, select_multi
from .github import resolve
from .events import InputRequired, emit, listener


def read_input(value):
    if value != "-":
        return value
    if sys.stdin.isatty():
        raise InputRequired("Pipe input on stdin.")
    return sys.stdin.read()


def recipient(action, identifier, prompt, plugin, amp_name=None, files=()):
    if files and action != "request":
        raise ValueError("Use --file with use request.")
    if plugin:
        if action != "access" or identifier or prompt:
            raise ValueError("Use use access --plugin FILE.zip")
        return {"id": share.install(plugin, name=amp_name)}
    if action == "list":
        return {"ids": sorted(amp.identifier for amp in installed_multis())}
    if action == "access":
        if prompt is not None:
            raise ValueError("Supply access tokens through stdin.")
        return {"id": share.access(identifier, name=amp_name)}
    if not identifier:
        raise InputRequired("Supply a Multi ID.")
    share.check_id(identifier)
    if action == "forget":
        forget_multi(identifier)
        return {"removed":identifier}
    if action != "request" or not prompt:
        raise InputRequired("Supply a prompt or - for stdin.")
    question = read_input(prompt)
    if files:
        from .context import attach_files
        question, attachment = attach_files(question, files)
        return share.ask(identifier, question, attachment=attachment)
    return share.ask(identifier, question)


def interview_data(obj):
    questions = builder.questions(obj.record,obj.data)
    answers = {q["id"]:builder.suggestion(obj.data,q["id"]) for q in questions}
    result = {"questions":questions,"answers":answers}
    citations = {s["title"]: obj.web.get("lore", {}).get(s["artifactId"], "")
                 for s in obj.data["sources"] if builder.evidence.is_evidence(s["title"])}
    if citations:
        result["evidence"] = citations
    return result


def execute_step(obj, step, *, files, answers, prompt, max_credits, plugin, export, pr, commit, preview_only, snapshot=None):
    stage = obj.data["stage"]
    if step == "status":
        return {}
    required = {"sources":"sources","interview":"interview","vibe":"preview",
                "evals":"scorecard","scorecard":"scorecard","install-share":"scorecard","share":"scorecard"}
    if step not in required:
        raise ValueError("Unknown build step.")
    if stage != required[step]:
        raise InputRequired(f"Current build stage is {stage}.")
    mode = builder.authorize("package" if step in ("install-share","share") else stage)
    if mode == "own" and step in ("sources","interview","evals"):
        raise InputRequired("Continue with the Builder plugin for own compute.")
    if step == "sources":
        if snapshot is not None:
            obj.import_snapshot(snapshot, budget=max_credits)
            return interview_data(obj)
        if ":text" in files:
            raise InputRequired("Pass text file paths when scripting.")
        pending = sum(s["state"] == "queued" for s in obj.data["sources"])
        if pending + len(files) > max_credits:
            raise InputRequired(f"Processing requires {pending+len(files)} credits. Set --max-credits.")
        obj.sources(list(files),budget=max_credits)
        return interview_data(obj)
    if step == "interview":
        draft = interview_data(obj)
        if answers is None:
            return draft
        if isinstance(answers,(str,Path)):
            text = read_input("-") if str(answers)=="-" else Path(answers).read_text(encoding="utf-8")
            answers = json.loads(text)
        if not isinstance(answers,dict):
            raise ValueError("Expected a JSON object keyed by question ID.")
        if set(answers)-set(draft["answers"]):
            raise ValueError("Unknown question ID.")
        for key in draft["answers"]:
            value = answers.get(key,"")
            if not isinstance(value,str) or (key!="personality" and not value.strip()):
                raise InputRequired(f"Supply an answer for {key}.")
        if len(answers.get("personality",""))>2000:
            raise ValueError("Keep Personality within 2,000 characters.")
        if max_credits < 1:
            raise InputRequired("Building requires --max-credits 1.")
        obj.interview(supplied=answers)
        return {"multi_id": obj.multi_id, "revision_id": obj.data["revision_id"],
                "skill_id": obj.data["revision_id"]}
    if step == "vibe":
        if not prompt or (not preview_only and max_credits < 1):
            raise InputRequired("Supply --prompt and --max-credits 1.")
        text = read_input(prompt).strip()
        if not text:
            raise ValueError("Empty prompt.")
        if snapshot is not None:
            from .snapshots import attach, reviewed
            rows = reviewed(snapshot)
            originals = obj.check_holdout(rows)
            question = text + " [snapshot " + snapshot + "]"
            assembled = attach(snapshot, text)
            count = len(rows)
            if len(assembled) > 100_000:
                raise ValueError("Select a smaller snapshot for this Vibe check.")
        else:
            question, assembled, count = resolve(text, pr=pr, commit=commit)
        assembled = style_prompt(assembled, limit=100_000)
        if preview_only:
            return {"prompt": assembled, "files": count, "cost": 0}
        history = obj.data.setdefault("previews",[obj.data["preview"]] if obj.data.get("preview") else [])
        answer = obj.model("preview",assembled,f"Vibe check {len(history)+1}")
        history.append(dict(prompt=question,answer=answer,candidate=obj.data.get("revision_id") or obj.web.get("skill") or obj.data["skillId"]))
        obj.save("scorecard")
        result = {"response": answer}
        if snapshot is not None:
            result["possible_disclosures"] = builder.evidence.leakage_warnings(answer, originals)
        return result
    if step == "evals" and not obj.data.get("scorecard"):
        if obj.web.get("cases") and not max_credits:
            return {"cases":obj.web["cases"]}
        if not obj.evals(budget=max_credits):
            return {"cases":obj.web["cases"]}
    if not obj.data.get("scorecard"):
        raise InputRequired("Complete the evaluations first.")
    if step in ("share","install-share"):
        result = {"studio_url":obj.url}
        if plugin:
            expected = obj.data.get("revision_id") or obj.web.get("skill") or obj.data.get("skillId")
            if not expected:
                raise InputRequired("This build has no saved skill ID.")
            result["id"] = share.install(plugin,export=export,expected=expected)
        return result
    record = client.api(obj.path+"?scorecard_status=1")
    if record["revision"] != obj.record["revision"]:
        raise RuntimeError("Build changed. Reload the scorecard.")
    return {"scorecard":obj.data["scorecard"],"reward":record.get("scorecard_reward")}


def build_step(step, name, **options):
    if step == "list":
        return {"workspaces":client.api("/workspaces")}
    ws = builder.workspace(name,step=="create")
    result = {"workspace_id": ws["id"], "multi_id": ws.get("multi_id") or "multi_" + ws["id"].removeprefix("ws_"), "name": ws["name"]}
    if step=="create":
        return result
    obj = builder.Build(ws,start=step=="sources")
    emit("stage",stage=obj.data["stage"],workspace_id=obj.ws)
    result.update(execute_step(obj,step,**options))
    result.update(stage=obj.data["stage"],revision=obj.record["revision"])
    state = {"sources":"awaiting_sources","interview":"awaiting_answers",
             "preview":"ready_for_vibe"}.get(obj.data["stage"],obj.data["stage"])
    if state == "scorecard":
        state = ("scorecard_ready" if obj.data.get("scorecard") else
                 "ready_to_evaluate" if obj.web.get("cases") else "ready_to_draft")
    result["state"] = state
    try:
        result["credits"] = client.credits()
    except (OSError,RuntimeError,ValueError,KeyError):
        emit("balance_unavailable")
    return result


def run(command, step=None, name=None, *, on_event=None, files=(), answers=None,
        prompt=None, max_credits=0, plugin=None, export=None, pr=None, commit=None, preview_only=False,
        amp_name=None, multi_name=None, read_stdin=False, board=None, synthesize=None, snapshot=None, website=None, attachment=None):
    """Return a JSON-compatible result. Deliver lifecycle events to on_event(dict)."""
    if multi_name is not None:
        if amp_name is not None:
            raise ValueError("Select one display name.")
        amp_name = multi_name
    context = listener.set(on_event if on_event is not None else lambda event: None)
    try:
        emit("started",command=command,step=step)
        if not isinstance(max_credits,int) or max_credits < 0:
            raise ValueError("Specify a nonnegative credit budget.")
        if (pr or commit or preview_only) and (command, step) != ("build", "vibe"):
            raise ValueError("GitHub options require build vibe.")
        if amp_name is not None and (command, step) != ("use", "access"):
            raise ValueError("Use --name with melitra use access.")
        if read_stdin and command != "ask":
            raise ValueError("Use --stdin with melitra ask.")
        if snapshot is not None and (command != "build" or step not in ("sources", "vibe") or files or pr or commit):
            raise ValueError("Use snapshot with build sources or vibe and no other inputs.")
        if synthesize is not None and board is None:
            raise ValueError("Synthesis requires a multiplayer session.")
        if website and (command != "ask" or board is not None):
            raise ValueError("Use --website with a single Multi ask.")
        if board is not None:
            if command != "ask" or name is not None:
                raise ValueError("Use --multiplayer with ask and omit --multi.")
            from .multiplayer import run_board
            result = run_board(board, prompt, max_credits=max_credits, synthesize=synthesize, read_stdin=read_stdin, attachment=attachment)
        elif command == "ask":
            from .session import run_ask
            from .settings import effective_settings

            selector = name if name is not None else effective_settings(Path.cwd()).amp
            amp = select_multi(selector, interactive=False)
            result = run_ask(amp.identifier, prompt, as_json=True, read_stdin=read_stdin, attachment=attachment, **({"website": website} if website else {}))
        elif command == "list":
            installations = installed_multis()
            entries = []
            for item in installations:
                entry = {"id": item.identifier, "name": item.name}
                if item.multi_id:
                    entry["multi_id"] = item.multi_id
                if item.identifier.startswith("skill_"):
                    entry["revision_id"] = item.identifier
                entries.append(entry)
            from .hosted_templates import hosted_multis

            by_id = {entry["id"]: entry for entry in entries}
            for row in hosted_multis(allow_signed_out=True):
                entry = by_id.setdefault(row["id"], {"id": row["id"], "name": row["name"]})
                entry.update(name=row["name"], revision_id=row["id"], kind=row["kind"], payer="caller")
                if row.get("description"):
                    entry["description"] = row["description"]
            result = {"multis": list(by_id.values()), "amps": [
                {"id": item["id"], "name": item["name"]} for item in by_id.values()
            ]}
        elif command == "use":
            result = recipient(step, name, prompt, plugin, amp_name, files)
        elif command == "credits":
            builder.authorize("login")
            result = client.credits()
        elif command == "build":
            if not step or (step!="list" and not name):
                raise InputRequired("Specify a build step and workspace.")
            with builder.paid_plan():
                builder.authorize("login")
                builder.require_paid_plan()
                result = build_step(step, name, files=files, answers=answers, prompt=prompt,
                                    max_credits=max_credits, plugin=plugin, export=export, pr=pr,
                                    commit=commit, preview_only=preview_only, snapshot=snapshot)
        else:
            raise ValueError("Use ask, list, build, credits or use in script mode.")
    except InputRequired:
        emit("input_required")
        raise
    except Exception as error:
        emit("failed",kind=type(error).__name__)
        raise
    else:
        emit("completed",command=command,step=step)
        return result
    finally:
        listener.reset(context)
