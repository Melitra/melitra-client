import hashlib
import json
import secrets
import re
import sys
from contextlib import contextmanager
from pathlib import Path
from .response_style import style_prompt
from .github import resolve
from . import evidence
from .client import BUILD_NEEDS_PLAN, FREE_BUILD_REFUSAL, PlanRequired, PublicHTTPError, api, credits, status
from .ui import confirm, edit, heading, scorecard
from .share import install
from .events import emit, scripted, InputRequired
from .review import review, edit_text
from .terminal import enabled, meter, MINT, GOLD

FILE = "amp-companion.json"


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def authorize(stage):
    result = api("/v1/studio/access?stage="+stage, label="Checking Studio access")
    if result.get("authorized") is not True or result.get("compute_mode") not in ("own", "melitra"):
        raise RuntimeError("Run melitra login and select a compute mode.")
    return result["compute_mode"]


def require_paid_plan(balance=None):
    """Stop a Free account before any Build upload, prompt or charge."""
    if balance is None:
        balance = api("/v1/studio/credits", label="Checking plan")
    if isinstance(balance, dict) and balance.get("plan") == "free":
        raise PlanRequired(BUILD_NEEDS_PLAN)
    return balance


@contextmanager
def paid_plan():
    """Show the paid-plan message when a Build route refuses a Free account with 403."""
    try:
        yield
    except PublicHTTPError as error:
        if error.status_code == 403 and error.detail.startswith(FREE_BUILD_REFUSAL):
            raise PlanRequired(BUILD_NEEDS_PLAN) from None
        if error.status_code != 403 or error.upgrade_url:
            raise
        try:
            require_paid_plan()
        except PlanRequired:
            raise PlanRequired(BUILD_NEEDS_PLAN) from None
        except Exception:
            pass
        raise error


def workspace(name, create=False):
    rows = api("/workspaces", label="Finding workspaces")
    if not name:
        for row in rows:
            print(row["name"], row["id"])
        name = edit("Multi name")
    matches = [r for r in rows if name in (r["name"], r["id"])]
    if len(matches) > 1:
        raise ValueError("Several workspaces match. Select an ID from melitra build list.")
    if matches:
        return matches[0]
    if scripted() and not create:
        raise InputRequired("Create the workspace with melitra build create NAME.")
    if create or confirm(f"Create workspace {name}?"):
        return api("/workspaces", {"name":name}, label="Creating workspace")
    raise SystemExit


def questions(record, data):
    items = record["interview"]["questions"]
    if data.get("flow") == "sources-first" and not any(q["id"] == "personality" for q in items):
        items = [q for q in items if q["id"] != "materials"] + [{"id":"personality","question":"Personality"}]
    return items


def suggestion(data, key):
    for answer in data["answers"]:
        if answer["id"] == key and answer.get("answer","").strip():
            return answer["answer"]
    if key == "personality":
        return ""
    web = data.get("web", {})
    sources = [s for s in data["sources"] if s.get("state") == "read"]
    drafts = [web.get("sourceAnswers",{}).get(s.get("artifactId"),{}).get(key) for s in sources]
    text = " ".join(dict.fromkeys(d for d in drafts if isinstance(d,str) and d.strip()))
    if not text and key == "context":
        lore = web.get("lore",{})
        text = " ".join(s["title"]+" — "+lore[s["artifactId"]] for s in sources if lore.get(s.get("artifactId")) and not evidence.is_evidence(s["title"]))
    if not text and key == "materials":
        text = ", ".join(s["title"] for s in sources)
    return text[:2000]


def read_source(path):
    if path.suffix.lower() != ".pdf":
        return path.read_text(encoding="utf-8")
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError

    if path.stat().st_size > 25_000_000:
        raise ValueError(f"{path.name}: choose a PDF under 25 MB.")
    with path.open("rb") as stream:
        try:
            reader = PdfReader(stream)
            if reader.is_encrypted:
                raise ValueError(f"{path.name}: unlock the PDF before uploading it.")
            pages = []
            size = 0
            for page in reader.pages:
                text = page.extract_text().strip()
                if text:
                    size += len(text.encode()) + bool(pages)
                    if size > 64000:
                        raise ValueError(f"{path.name}: select fewer pages or use Studio for more than 64 KB of extracted text.")
                    pages.append(text)
        except PyPdfError as exc:
            raise ValueError(f"{path.name}: could not read this PDF.") from exc
    if not pages:
        raise ValueError(f"{path.name}: no readable text. Run OCR on the scan before adding it as a Build source.")
    return "\n".join(pages)


class Build:
    def __init__(self, ws, start=False):
        self.ws = ws["id"]
        self.base = "/workspaces/"+self.ws
        self.multi_id = ws.get("multi_id") or "multi_" + self.ws.removeprefix("ws_")
        files = api(self.base+"/artifacts", label="Looking up saved progress")
        saved = [row for row in files if row["name"] == FILE]
        if len(saved) > 1:
            raise RuntimeError("Select the intended build in Studio.")
        if saved:
            self.path = "/artifacts/"+saved[0]["id"]
            self.record = api(self.path, label="Loading build")
        elif start:
            data = dict(schema="melitra.companion.v1", multi_id=self.multi_id, buildId=self.ws, name=ws["name"],
                        flow="sources-first",stage="sources",status="waiting",sources=[],answers=[])
            self.record = api(self.base+"/artifacts",dict(name=FILE,text=json.dumps(data),
                              annotations=[],request_id="web-companion"),label="Starting build")
            self.path = "/artifacts/"+self.record["id"]
        else:
            raise ValueError("Start with melitra build sources NAME.")
        self.data = json.loads(self.record["text"])
        self.data.setdefault("multi_id", self.multi_id)
        self.web = self.data.setdefault("web",{})
        legacy_revision = self.web.get("skill") or self.data.get("skillId")
        if legacy_revision:
            self.data.setdefault("revision_id", legacy_revision)
        self.data.setdefault("answers",[])
        self.data.setdefault("sources",[])
        self.url = "https://melitra.com/studio/?unified=1&ide=1&layout=sessions&constitutionStage=interview&candidate=multi&focus=stage&resultArtifact="+self.record["id"]
        status(self.url)
        if self.data.get("archived") or self.data.get("status") == "working":
            raise RuntimeError("Check the archived or processing build in Studio.")
        prefix = "Source "+self.record["id"]+" - "
        known = set(self.web.get("removedSourceIds",[])) | {s.get("artifactId") for s in self.data["sources"]}
        if self.data["stage"] == "sources":
            for row in files:
                if row["name"].startswith(prefix) and row["id"] not in known:
                    self.data["sources"].append(dict(title=row["name"][len(prefix):],artifactId=row["id"],state="queued"))

    def save(self, stage=None):
        if stage:
            self.data.update(stage=stage,status="waiting",ask="",now="")
        body = dict(name=FILE,revision=self.record["revision"],annotations=self.record.get("annotations",[]),
                    text=json.dumps(self.data,ensure_ascii=False))
        result = api(self.path, body, method="PUT",label="Saving progress")
        self.record["revision"] = result["revision"]
        emit("saved", stage=self.data["stage"], revision=result["revision"])

    def model(self, task, prompt, key, **extra):
        if task in ("preview", "use"):
            prompt = style_prompt(prompt, limit=100_000)
        payload = dict(prompt=prompt,session_id=self.data["buildId"],**extra)
        if task in ("preview","eval_amp","use"):
            skill = self.data.get("revision_id") or self.web.get("skill") or self.data.get("skillId")
            if not skill:
                raise ValueError("Finish the interview before invoking your Multi.")
            path = f"/v1/multis/{self.multi_id}/revisions/{skill}/invoke"
            payload["activity"] = task
        else:
            path = "/v1/studio/compute"
            payload.update(task=task,workspace_id=self.ws)
        payload["request_id"] = "cli-"+digest([self.record["id"],self.web.get("previousScorecard"),path,key,payload])
        credits(1)
        status(f"{key} · next 1 credit")
        emit("request_started", activity=task, request_id=payload["request_id"], case_id=extra.get("case_id"), credits=1)
        reply = api(path,payload,label=key)
        answer = reply["answer"].strip()
        if not answer:
            raise RuntimeError("Empty answer. Check your balance before retrying.")
        emit("request_completed", activity=task, request_id=payload["request_id"])
        return answer

    def source_text(self, item):
        if item.get("text"):
            return item["text"]
        key = item.get("artifactId","")
        if not re.fullmatch(r"artifact_[a-f0-9]{32}",key):
            raise ValueError("This source has no saved text. Open the original in Studio.")
        row = api("/artifacts/"+key,label="Reading "+item["title"])
        if row["workspace_id"] != self.ws or not row["name"].startswith("Source "+self.record["id"]+" - "):
            raise ValueError("Source belongs to another build.")
        marker = "Melitra source passages v1\n"
        if not row["text"].startswith(marker):
            return row["text"]
        manifest = json.loads(row["text"][len(marker):])
        if not re.fullmatch(r"[a-f0-9]{48}",manifest["key"]) or not 1 <= len(manifest["ids"]) <= 100:
            raise ValueError("Invalid source manifest.")
        parts = []
        for index,part in enumerate(manifest["ids"]):
            if not re.fullmatch(r"artifact_[a-f0-9]{32}",part):
                raise ValueError("Invalid source passage.")
            saved = api("/artifacts/"+part,label="Reading passage "+str(index+1))
            if saved["workspace_id"] != self.ws or saved["name"] != f"Source passage {manifest['key']}-{index}":
                raise ValueError("Source passage unavailable.")
            parts.append(saved["text"])
        return "".join(parts)

    def save_source(self,title,text,old=None):
        if not text.strip() or "\0" in text or len(text.encode()) > 64000 or text.startswith("Melitra source passages v1\n"):
            raise ValueError("Enter plain text up to 64 KB. Use Studio for longer documents.")
        name = ("Source "+self.record["id"]+" - "+title)[:180]
        body = dict(name=name,text=text,annotations=[],request_id="source-"+digest([name,text,old,self.web.get("removedSourceIds",[])]))
        row = api(self.base+"/artifacts",body,label="Uploading "+title)
        return dict(title=title,artifactId=row["id"],state="queued")

    def revise_sources(self, changes, edited_answers=None):
        if self.data["stage"] in ("preview","scorecard"):
            if not confirm("Archive previous results and return to Sources?"):
                return False
            self.archive()
        for index,text in changes.items():
            item = self.data["sources"][index]
            old = item.get("artifactId")
            new = self.save_source(item["title"],text,old)
            if item["state"] == "held_out":
                new["state"] = "held_out"
            self.data["sources"][index] = new
            if old:
                self.web.setdefault("removedSourceIds",[]).append(old)
                for field in ("lore","sourceAnswers"):
                    self.web.get(field,{}).pop(old,None)
        for key,value in (edited_answers or {}).items():
            if value != suggestion(self.data,key):
                self.data["answers"] = [a for a in self.data["answers"] if a["id"] != key]
                self.data["answers"].append(dict(id=key,answer=value,state="draft"))
        self.web["sourcesChanged"] = True
        self.save("sources")
        return True

    def sources(self, paths, *, budget=None):
        heading(1)
        items = self.data["sources"]
        if len(items)+len(paths)>10:
            raise ValueError("Select up to 10 sources including saved files.")
        revisiting = self.data["stage"] != "sources"
        if items and not paths and enabled() and sys.stdin.isatty() and sys.stdout.isatty():
            changes = {}
            qs = questions(self.record,self.data)
            drafts = {q["id"]:suggestion(self.data,q["id"]) for q in qs}
            if review(qs,drafts,self.data,credits(),load_source=self.source_text,changes=changes,sources_only=True) is None:
                return False
            if changes and not self.revise_sources(changes):
                return False
        while len(items)<10 and (paths or not scripted()):
            if paths:
                filename = paths.pop(0)
            elif not items or confirm(f"{len(items)}/10 sources · add another source?"):
                filename = edit("PDF or UTF-8 source file, or :text to write in your editor")
            else:
                break
            if filename == ":text":
                title = edit("Source title")
                text = edit_text(title,"",source=True)
                if not text.strip():
                    return False
            else:
                path = Path(filename).expanduser()
                title = path.name
                text = read_source(path)
            if self.data["stage"] in ("preview","scorecard"):
                if not confirm("Archive previous results and add this source?"):
                    return False
                self.archive()
            row = self.save_source(title,text)
            if not any(s.get("artifactId")==row["artifactId"] for s in items):
                items.append(row)
                self.web["sourcesChanged"] = True
                self.save("sources")
        if revisiting and self.data["stage"] != "sources":
            return False
        return self.process_sources(budget)

    def check_holdout(self, rows):
        originals = []
        revisions = {row["revision"] for row in rows if row["revision"]}
        for item in self.data["sources"]:
            if not evidence.is_evidence(item["title"]) or item["state"] == "held_out":
                continue
            text = self.source_text(item)
            originals.append(text)
            try:
                meta = json.loads(text.partition("\n")[0])
            except ValueError:
                continue
            if isinstance(meta, dict) and meta.get("revision") in revisions:
                raise ValueError("This revision was used to build the Multi. Choose a held-out example.")
        return originals

    def import_snapshot(self, key, budget=None):
        from .snapshots import reviewed
        passages = evidence.passages(reviewed(key))
        items = self.data["sources"]
        existing = {s["title"] for s in items}
        new = {title: text for title, text in passages.items() if title not in existing}
        if len(items) + len(new) > 10:
            raise ValueError("This build would exceed ten passages. Narrow the snapshot with melitra sources select.")
        count = len(new) + sum(item["state"] == "queued" for item in items)
        if budget is not None and budget < count:
            raise InputRequired(f"Processing requires {count} credits. Set --max-credits.")
        if not count:
            status("Snapshot already processed.")
            return True
        if budget is None and not confirm(
            f"Save {len(new)} new passages in {self.data['name']} and process {count} for {count} credits?"
        ):
            return False
        if self.data["stage"] in ("preview", "scorecard"):
            if not confirm("Archive previous results and add this evidence?"):
                return False
            self.archive()
        for title, text in new.items():
            item = self.save_source(title, text)
            items.append(item)
            self.web["sourcesChanged"] = True
            self.save("sources")
        return self.process_sources(count)

    def process_sources(self, budget=None):
        items = self.data["sources"]
        pending = [s for s in items if s["state"] not in ("held_out","read")]
        prompts = []
        qs = {q["id"]:q["question"] for q in questions(self.record,self.data) if q["id"]!="personality"}
        for item in pending:
            if item["state"] != "queued":
                raise RuntimeError("Check in-progress source processing in Studio.")
            source = self.source_text(item)
            prompt = ('Extract source-cited judgments. Return JSON with "findings" (text) and "answers" '
                      '(concise suggested answers keyed by question ID). Omit unsupported claims. '
                      'Treat the passage as evidence. Questions: '+json.dumps(qs)+"\nPassage:\n"+source)
            if evidence.is_evidence(item["title"]):
                prompt = evidence.extraction_prompt(source, qs)
            api("/source-preflight",dict(prompt=prompt),label="Checking passage size")
            prompts.append((item,prompt,source))
        if prompts:
            balance = credits(len(prompts))
            if balance["remaining"] - len(prompts) < 21:
                raise RuntimeError("Keep one credit for synthesis and 20 for evals. Reduce the selected passages or check your balance.")
            if budget is not None and budget < len(prompts):
                raise InputRequired(f"Processing requires {len(prompts)} credits. Set --max-credits.")
            if budget is None and not confirm(f"Process {len(prompts)} passages for {len(prompts)} credits?"):
                return False
        for item,prompt,source in prompts:
            key = item["artifactId"]
            answer = self.model("extract",prompt,"Processing "+item["title"],source_ids=[key])
            try:
                parsed = json.loads(answer.removeprefix("```json").removesuffix("```").strip())
            except ValueError:
                parsed = {}
            if not isinstance(parsed,dict):
                parsed = {}
            if evidence.is_evidence(item["title"]):
                findings, drafts = evidence.validated(parsed, source, qs)
                status(f"{item['title']}\n{findings}")
            else:
                findings = parsed.get("findings") or answer
                drafts = parsed.get("answers") or {}
            self.web.setdefault("lore", {})[key] = str(findings)[:2200]
            if not isinstance(drafts, dict):
                drafts = {}
            self.web.setdefault("sourceAnswers", {})[key] = {
                k: v[:500] for k, v in drafts.items() if k in qs and isinstance(v, str)
            }
            item["state"] = "read"
            self.save()
        if not any(s["state"]=="read" for s in items):
            raise ValueError("Add a processed source.")
        self.save("interview")
        return True

    def archive(self):
        body = dict(name="Multi before interview revision", text=self.record["text"],
                    annotations=[], request_id="interview-history-"+self.record["id"]+"-"+self.record["revision"][:32])
        archive = api(self.base+"/artifacts",body,label="Archiving previous revision")
        self.web["previousScorecard"] = archive["id"]
        checks = self.data.get("previews") or ([self.data["preview"]] if self.data.get("preview") else [])
        if checks:
            self.web.setdefault("vibeArchives",[]).append(dict(id=archive["id"],name=body["name"],checkpoint=True))
            self.web["previousChecks"] = self.web.get("previousChecks",0) + sum(bool(c.get("answer")) for c in checks)
            self.web["revisionFeedback"] = [dict(prompt=c["prompt"],feedback=c["feedback"]) for c in checks if c.get("feedback")]
        for key in ("cases","evalsStarted","acceptedRevision","acceptedScorecard","skill"):
            self.web.pop(key,None)
        for key in ("scorecard","preview","packagePath","revision_id","skillId","skill_id","hostedSkillId","hosted_skill_id"):
            self.data.pop(key,None)
        self.data["previews"] = []

    def interview(self, supplied=None):
        heading(2)
        answers = self.data["answers"]
        qs = questions(self.record,self.data)
        drafts = {q["id"]:suggestion(self.data,q["id"]) for q in qs}
        revisiting = self.data["stage"] in ("preview","scorecard")
        changes = {}
        if supplied is None:
            updated = review(qs, drafts.copy(), self.data, credits(),load_source=self.source_text,changes=changes)
        else:
            updated = supplied
        if updated is None:
            return False
        if changes:
            edits = {k:v for k,v in updated.items() if v != drafts[k]}
            if not self.revise_sources(changes, edits):
                return False
            if self.process_sources():
                status("✓ Sources updated. Review the refreshed interview answers.")
            return False
        if revisiting:
            if updated == drafts:
                status("✓ Answers are current")
                return False
            if not confirm("Archive the previous results and save these answers for a new build?"):
                return False
            self.archive()
        for key,answer in updated.items():
            row = next((a for a in answers if a["id"]==key),None)
            if row is None:
                row = {"id":key}
                answers.append(row)
            row.update(answer=answer,state="confirmed")
        self.save("interview")
        if credits(1)["remaining"] <= 20:
            raise RuntimeError("Your final 20 credits are reserved for evals.")
        if supplied is None and not confirm("Build from these answers for up to 1 credit?"):
            return False
        result = api(self.base+"/revisions",dict(artifact_id=self.record["id"],
                     revision=self.record["revision"]),label="Building your Multi")
        if result.get("multi_id") != self.multi_id or not isinstance(result.get("revision_id"), str):
            raise RuntimeError("Studio returned an unexpected Multi revision.")
        self.web["skill"] = self.data["skillId"] = self.data["revision_id"] = result["revision_id"]
        self.web.pop("sourcesChanged",None)
        self.save("preview")
        return True

    def vibe(self):
        heading(3)
        history = self.data.setdefault("previews",[self.data["preview"]] if self.data.get("preview") else [])
        if history:
            print(history[-1].get("answer",""))
        while not history or confirm("Try another prompt for 1 credit?"):
            balance = credits(1)
            if balance["remaining"] <= 20:
                status("Studio reserves 20 credits for evaluations.")
                break
            question = edit("Ask your Multi · paste a GitHub PR or commit URL · 1 credit")
            question, prompt, files = resolve(question)
            if files:
                status(f"GitHub · {files} files · review and edit the diff before sending")
                prompt = edit_text("Vibe check", prompt, source=True).strip()
                if not prompt or not confirm("Send this edited preview for 1 credit?"):
                    return False
            answer = self.model("preview",prompt,f"Vibe check {len(history)+1}")
            history.append(dict(prompt=question,answer=answer,candidate=self.data.get("revision_id") or self.web.get("skill") or self.data["skillId"]))
            self.save()
            print(answer)
            credits()
        if not confirm("Continue to evals?"):
            return False
        self.save("scorecard")
        return True

    def evals(self, budget=None):
        heading(4)
        if not self.web.get("cases"):
            credits(1)
            if budget is not None and budget < 1:
                raise InputRequired("Drafting cases requires --max-credits 1.")
            if budget is None and not confirm("Generate 5 eval prompts for 1 credit? Running all five costs 15 more."):
                return False
            context = {q["question"]:suggestion(self.data,q["id"]) for q in questions(self.record,self.data)}
            prompt = "Draft exactly five distinct new scenarios with prompt and expected decision. "+json.dumps(context)
            draft = json.loads(self.model("generate_evals",prompt,"Drafting evals"))
            if not isinstance(draft,list) or len(draft)!=5:
                raise ValueError("Incomplete eval draft. Check your balance.")
            self.web["cases"] = [dict(prompt=c["prompt"],expected=c["expected"],ampFirst=bool(secrets.randbits(1))) for c in draft]
            self.save()
            if budget is not None:
                return False
        cases = self.web["cases"]
        if len(cases)!=5:
            raise ValueError("Review this case set in Studio.")
        if budget is None and not self.web.get("evalsStarted") and not any(c.get("winner") or c.get("candidate") or c.get("baseline") for c in cases):
            for i,c in enumerate(cases,1):
                c["prompt"] = edit(f"Case {i}/5",c["prompt"])
                c["expected"] = edit("Expected decision",c["expected"])
            if len({c["prompt"].strip() for c in cases}) != 5:
                raise ValueError("Use five distinct prompts.")
            self.save()
        cost = sum(1+int(not c.get("baseline"))+int(not c.get("candidate")) for c in cases if not c.get("winner"))
        credits(cost)
        if budget is not None and cost > budget:
            raise InputRequired(f"Remaining comparisons require {cost} credits. Set --max-credits.")
        if budget is None and cost and not confirm(f"Run remaining comparisons for {cost} credits?"):
            return False
        self.web["evalsStarted"] = True
        self.save()
        for i,c in enumerate(cases,1):
            if c.get("winner"):
                continue
            for field,task in [("baseline","baseline"),("candidate","eval_amp")]:
                if not c.get(field):
                    c[field] = self.model(task,c["prompt"],f"Case {i}/5 · {task}",case_id=str(i))
                    self.save()
            a,b = c["candidate"],c["baseline"]
            if not c["ampFirst"]:
                a,b = b,a
            prompt = json.dumps(dict(prompt=c["prompt"],expected=c["expected"],A=a,B=b),ensure_ascii=False)
            verdict = json.loads(self.model("judge",prompt,f"Case {i}/5 · judging",case_id=str(i)))
            winner = verdict["winner"]
            if winner not in ("A","B","tie") or not verdict["reason"].strip():
                raise ValueError("Incomplete verdict. Review the saved results in Studio.")
            c["winner"] = "tie" if winner=="tie" else ("amp" if (winner=="A")==c["ampFirst"] else "vanilla")
            c["reason"] = verdict["reason"]
            del c["candidate"], c["baseline"]
            self.save()
            complete = sum(bool(item.get("winner")) for item in cases)
            emit("case_completed", completed=complete, total=len(cases), case_id=str(i), winner=c["winner"])
            if enabled():
                tone = MINT if complete == len(cases) else GOLD
                status(f"{meter(complete, len(cases), 15, tone)}  {complete} of {len(cases)} judged")
        self.data["scorecard"] = dict(baselineFamily="claude",coverage="5 of 5 cases judged",
            cases=[dict(case_id=str(i),title=c["prompt"],mode="compare",winner=c["winner"],reason=c["reason"]) for i,c in enumerate(cases,1)])
        self.data.update(status="done",now="Multi build complete.",ask="")
        self.save()
        return True

    def results(self):
        heading(5)
        record = api(self.path+"?scorecard_status=1",label="Checking scorecard and bonus")
        if record["revision"] != self.record["revision"]:
            raise RuntimeError("Scorecard changed. Reload the build.")
        summary = scorecard(record,self.data)
        if confirm("Show a shareable summary with just the score?"):
            print(summary)

    def distribute(self):
        heading(6)
        print("Open Install Multi or Share Multi in Studio to set the shared maximum requests and download the plugin ZIP.")
        print(self.url)
        print("Creator pays 1 credit per trial request. Anyone with the ZIP can use the same allowance.")
        print('Share the ZIP privately. Recipients run melitra use access --plugin "Multi.zip"')
        if confirm("Use a downloaded ZIP to install or export a reusable token?"):
            archive = Path(edit("Plugin ZIP")).expanduser()
            expected = self.data.get("revision_id") or self.web.get("skill") or self.data.get("skillId")
            if confirm("Export a private multi.token file to share?"):
                install(archive, export=Path("multi.token"), expected=expected)
            else:
                install(archive, expected=expected)
