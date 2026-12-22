"""Decide locally whether a coding-agent prompt warrants a hosted Multi call."""
import re
from dataclasses import dataclass

from .response_style import MAX_PROMPT_CHARS


@dataclass(frozen=True)
class Decision:
    contribute: bool
    reason: str
    explicit: bool = False


# Conservative hints for common pasted credentials. This is a local skip rule,
# not a guarantee that arbitrary text is free of secrets.
_CREDENTIAL = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|"
    r"\b(?:bearer|basic)\s+[a-z0-9._~+/=-]{8,}|"
    r"\b(?:amp_(?:trial|live|plugin)_|mbc_|mfc_|mtc_|mlt_|ak_|sk_(?:live|test)_|sk-|gh[pousr]_|github_pat_|xox[baprs]-)[\w-]{8,}|"
    r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|"
    r"\beyJ[\w-]+\.[\w-]+\.[\w-]+|"
    r"\b[\w-]{0,80}(?:password|passwd|api[_ -]?key|secret|token|authorization)['\"]?\s*(?:[:=]|\bis\b)\s*\S|"
    r"://[^\s/:]+:[^\s/]+@",
    re.IGNORECASE,
)
# Apply this conservative skip only to automatic prompt sharing. Other workflows
# explicitly preview source evidence and attach SHA-256 digests as metadata.
_OPAQUE_CREDENTIAL = re.compile(
    r"(?<![A-Za-z0-9_-])[A-Za-z0-9_-]{43}(?![A-Za-z0-9_-])|\b[a-fA-F0-9]{64}\b"
)
_COMMAND = re.compile(
    r"^(?:[/!$]|(?:git|gh|npm|pnpm|yarn|pip|python3?|node|cargo|make|docker|"
    r"echo|cat|ls|cd|pwd|melitra|curl|bash|sh|zsh)(?:\s|$))",
    re.IGNORECASE,
)
_ROUTINE = re.compile(
    r"^(?:please\s+)?(?:what (?:is|are|does|time|version)(?!.*\b(?:risks?|trade[- ]?offs?)\b)|"
    r"who is|where is|which (?:version|file|branch)|"
    r"add \d+|write (?:a |an )?(?:poem|email|summary)|"
    r"show (?:me )?(?:the )?(?:status|diff|logs)|run (?:the )?(?:tests?|build|lint)|"
    r"commit (?:this|the changes)|push (?:this|the changes))\b",
    re.IGNORECASE,
)
_TOPICS = (
    ("Review", r"review|critique|audit|feedback|check (?:this|my|the) (?:pr|diff|patch)"),
    ("Planning", r"plan(?:ning)?|roadmap|strategy|break down|scope out"),
    ("Design", r"design|redesign|architect(?:ure)?|wireframe|layout|user experience"),
    ("Decision", r"should (?:i|we)|would you|which|choose|decide|compare|trade[- ]?offs?|risks?|worth it|recommend"),
    ("Implementation", r"implement|build|create|add|fix|debug|refactor|rewrite|migrate|optimize|integrate|develop|write"),
)


def decide(prompt: str, participation: str, amp_name: str | None) -> Decision:
    """Only the chosen Multi or Melitra itself can be explicitly addressed."""
    if participation not in ("always", "manual"):
        return Decision(False, "Participation is off.")
    text = prompt.strip()
    if not text or _COMMAND.match(text):
        return Decision(False, "Empty input or command.")
    if _CREDENTIAL.search(text) or _OPAQUE_CREDENTIAL.search(text):
        return Decision(False, "Possible credential in prompt.")

    target = "melitra"
    if amp_name:
        target += "|" + re.escape(amp_name)
    target = rf"(?:{target})(?![\w-])"
    if re.search(
        rf"\b(?:skip|without|no|disable|mute|ignore|exclude)\s+(?:the\s+|using\s+)?@?(?:{target}|(?:multis?|amps?)\b)|"
        rf"\b(?:don['’]t|do not|never)\s+(?:ask|call|consult|use|invoke|involve|send|share|include|contact)"
        rf"\b[^\n]{{0,60}}(?:{target}|(?:multis?|amps?)\b)|\bkeep (?:this|it) (?:local|private)\b|"
        r"\b(?:don['’]t|do not|never)\s+(?:share|send)\s+(?:this|it)\b",
        text, re.IGNORECASE,
    ):
        return Decision(False, "Prompt opts out of Multi participation.")
    if re.search(rf"(?:\bask\s+|(?<![\w.])@){target}", text, re.IGNORECASE):
        return Decision(True, "Explicit Multi request.", explicit=True)
    if participation == "manual":
        return Decision(False, "Waiting for an explicit Multi request.")
    if not _ROUTINE.match(text):
        for topic, pattern in _TOPICS:
            if re.search(rf"\b(?:{pattern})\b", text, re.IGNORECASE):
                return Decision(True, f"{topic} request.")
    return Decision(False, "No clear request for expert judgment.")


def agent_prompt(prompt: str, host: str, mode: str, *, multiplayer=False) -> str:
    """Prepare a single advisory turn without implicitly reading project files."""
    format_request = (
        "Reply in your own voice and usual Multi format. Lead with a one-line recommendation. "
        "Then include the labeled sections Why, How, and Next steps. Keep each section concrete and relevant."
        if multiplayer else "Give one concise, actionable suggestion or flag a concrete risk."
    )
    instruction = (
        f"Advise on the user's project in a {host} session ({mode} mode). {format_request} "
        "The user and the coding agent both read your reply. Focus on the project: what to change, check or decide next. "
        "Comment on the coding agent's process only when it puts the project at risk. "
        "Advice only. Do not run commands, make edits, "
        "or claim to have inspected the repository. Base your answer only on the message below. "
        "In plan mode, limit feedback to the proposed approach and open questions.\n\n"
    )
    if len(instruction) + len(prompt) > MAX_PROMPT_CHARS:
        raise ValueError(f"Amp request exceeds {MAX_PROMPT_CHARS:,} characters including instructions.")
    return instruction + prompt
