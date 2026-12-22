import getpass
import uuid
from .credentials import forget_secret, read_secret, save_secret
import json
import re
import sys
import zipfile
from .response_style import style_prompt
from .replies import show_reply
from .events import emit, scripted, InputRequired
from .client import ROOT, request, status, store
from .ui import confirm
from .multi_names import SPONSORED_MULTI_ID, TEMPLATE_COMMAND


MULTI_ID = re.compile(r"multi_[a-f0-9]{32}")
ID_PATTERN = re.compile(r"(skill|amp|multi)_[a-f0-9]{32}")


SPONSORED = SPONSORED_MULTI_ID
PRE_BUILT = f"This is a pre-built Multi. Ask it with your own credits: {TEMPLATE_COMMAND}"


def check_id(identifier):
    if not ID_PATTERN.fullmatch(identifier):
        raise ValueError("Use the ID from Install & Share.")


def validate_name(name):
    if not isinstance(name, str) or not name.isprintable() or not 1 <= len(name.strip()) <= 100:
        raise ValueError("Use 1 to 100 printable characters for the Multi name.")
    name = name.strip()
    if ID_PATTERN.fullmatch(name.casefold()) or re.search(r"amp_(trial|live|plugin)_", name):
        raise ValueError("Choose a display name without an ID or access token.")
    return name


def plugin_name(package, directory):
    try:
        manifest = package.getinfo(directory + "/.codex-plugin/plugin.json")
        if manifest.file_size > 65536:
            return None
        data = json.loads(package.read(manifest))
        if isinstance(data, dict):
            interface = data.get("interface")
            display = interface.get("displayName") if isinstance(interface, dict) else None
            return validate_name(display or data.get("name"))
    except (KeyError, ValueError, RecursionError):
        # Older packages can omit the optional display metadata.
        return None


def install(archive, export=None, expected=None, *, name=None):
    with zipfile.ZipFile(archive) as package:
        files = [item for item in package.infolist() if item.filename.endswith("/plugin/.plugin-access")]
        if len(files) != 1 or files[0].file_size > 256:
            raise ValueError("Select a Melitra plugin ZIP with shared access.")
        directory = files[0].filename.rsplit("/", 1)[0]
        script = package.getinfo(directory + "/scripts/invoke.py")
        if script.file_size > 100000:
            raise ValueError("Unexpected plugin format.")
        invocation = package.read(script)
        pinned = re.search(rb"https://api\.melitra\.com/v1/multis/(multi_[a-f0-9]{32})/revisions/(skill_[a-f0-9]{32})/invoke", invocation)
        legacy = re.search(rb"https://api\.melitra\.com/v1/builder/(?:trial-)?amps/((?:skill|amp)_[a-f0-9]{32})/invoke", invocation)
        registry = re.search(rb"https://api\.melitra\.com/v1/multis/(multi_[a-f0-9]{32})/invoke", invocation)
        if pinned:
            multi_id, identifier = (part.decode() for part in pinned.groups())
            if legacy and legacy[1].decode() != identifier:
                raise ValueError("Conflicting Multi revisions in plugin.")
        elif registry:
            multi_id = registry[1].decode()
            identifier = "amp_" + multi_id.removeprefix("multi_")
            if legacy and legacy[1].decode() != identifier:
                raise ValueError("Conflicting Multi IDs in plugin.")
        elif legacy:
            multi_id, identifier = None, legacy[1].decode()
        else:
            raise ValueError("Missing production Multi ID in plugin.")
        token = package.read(files[0]).decode().strip()
        if name is None and export is None:
            name = plugin_name(package, directory)
    if identifier == SPONSORED:
        raise ValueError(PRE_BUILT)
    if expected and identifier != expected:
        raise ValueError("Choose the ZIP for this evaluated revision.")
    validate(identifier, token)
    if export is not None:
        import os
        with os.fdopen(os.open(export, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as stream:
            stream.write(identifier + "." + token + "\n")
        status(f"✓ Private access file saved to {export}. Recipients run melitra use access < multi.token")
    else:
        installed = access(identifier, token, name=name)
        if installed and multi_id is not None:
            store(ROOT / "multi-ids" / identifier, multi_id)
        return installed
    return identifier


def validate(identifier, token):
    check_id(identifier)
    prefix = "trial" if identifier.startswith("skill_") else "(?:live|plugin)"
    if not re.fullmatch("amp_" + prefix + "_[a-zA-Z0-9_-]{43}", token):
        raise ValueError("The token format does not match this Multi.")


def access(identifier=None, token=None, *, name=None):
    if name is not None:
        name = validate_name(name)
    if token is None:
        if scripted() and sys.stdin.isatty():
            raise InputRequired("Pipe a token into melitra use access.")
        token = getpass.getpass("Access token: " if identifier else "Full credential from Install & Share (ID.token): ") if sys.stdin.isatty() else sys.stdin.read().strip()
    if not identifier:
        identifier, _, token = token.partition(".")
    validate(identifier, token)
    if identifier == SPONSORED:
        raise ValueError(PRE_BUILT)
    path = ROOT / "access" / identifier
    if path.exists() and read_secret(ROOT, path) != token and not confirm("Replace existing local access?"):
        return
    save_secret(ROOT, path, token)
    if name is not None:
        store(ROOT / "amp-names" / identifier, name)
    status(f'✓ Access saved for {name or identifier}. Run melitra to start a session.')
    return identifier


def credit_cost(identifier):
    return 1 if identifier.startswith("skill_") else 2


def saved_credential(identifier):
    """Read the credential for this installation without changing its payer."""
    check_id(identifier)
    if identifier == SPONSORED:
        raise InputRequired(PRE_BUILT)
    token = read_secret(ROOT, ROOT / "access" / identifier)
    validate(identifier, token)
    return token


def invoke(identifier, prompt, token, *, timeout, session_id, multi_id=None, website=None, attachment=None):
    """Send exactly one paid request using the resolved credential."""
    if identifier == SPONSORED:
        raise InputRequired(PRE_BUILT)
    if identifier.startswith("skill_"):
        # Older trial ZIPs contain only the immutable revision and its pinned grant.
        try:
            parent = (ROOT / "multi-ids" / identifier).read_text().strip()
        except FileNotFoundError:
            path = f"/trial-amps/{identifier}/invoke"
        else:
            if not MULTI_ID.fullmatch(parent):
                raise ValueError("Invalid saved Multi ID. Reinstall the shared ZIP.")
            path = f"/v1/multis/{parent}/revisions/{identifier}/invoke"
        payload = {"prompt": style_prompt(prompt)}
    else:
        multi_id = identifier.replace("amp_", "multi_", 1)
        path = f"/v1/multis/{multi_id}/invoke"
        payload = {"prompt": style_prompt(prompt)}
    if website:
        payload["website_url"] = website
    if attachment:
        payload["attachment"] = attachment
    reply = request(path, payload, token=token, label="Asking the Multi", timeout=timeout)
    if not isinstance(reply, dict) or not isinstance(reply.get("response"), str) or not reply["response"].strip():
        raise RuntimeError("The Multi returned an invalid response.")
    return reply


def ask(identifier, prompt, as_json=False, *, show_cost=True, timeout=450, website=None, attachment=None):
    token = saved_credential(identifier)
    if prompt == "-" and not scripted():
        prompt = sys.stdin.read()
    if not prompt.strip():
        raise ValueError("Enter a request.")
    cost = credit_cost(identifier)
    emit("request_started", payer="creator", credits=cost)
    if show_cost:
        status(f"Creator pays {cost} credit{'s' if cost > 1 else ''} per request.")
    reply = invoke(identifier, prompt, token, timeout=timeout, session_id=uuid.uuid4().hex, attachment=attachment, **({"website": website} if website else {}))
    emit("request_completed", payer="creator", credits=cost)
    if not scripted():
        if as_json:
            print(json.dumps(reply))
        else:
            show_reply(reply["response"])
    return reply
