"""Melitra public desktop OAuth and Builder HTTP client."""
import base64
import hashlib
import json
import os
import re
import secrets
import shutil
import tempfile
import time
import unicodedata
import webbrowser
from datetime import datetime
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .credentials import read_secret, save_secret
from .events import InputRequired, emit, scripted
from .terminal import GOLD, PURPLE, enabled, meter, paint, status, working

ROOT = Path.home() / ".melitra"
API = "https://api.melitra.com"
BUILDER = API + "/v1/builder"
ISSUER = BUILDER + "/oauth"
APP = "https://melitra.com"
UPGRADE_URL = APP + "/app?upgrade=basic"
# The only server texts shown verbatim. Any other 403 or 429 text keeps the fixed message.
FREE_BUILD_REFUSAL = "Building a Multi needs Basic."
FREE_MESSAGES = {
    429: ("Free credits exhausted",),
    403: ("Your 30-day Free window has ended", FREE_BUILD_REFUSAL),
}
BUILD_NEEDS_PLAN = ("Building a Multi needs a paid plan. Free includes the four pre-built Multis: "
                    'run melitra list, then melitra templates NAME "question". Upgrade: ' + UPGRADE_URL)


def store(path, value):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
        tmp.write(value)
    os.replace(tmp.name, path)


class SessionExpired(InputRequired):
    """The server rejected the saved Builder authorization."""


# Older CLI versions registered this loopback host and path for every login.
LEGACY_CLIENT = "melitra-desktop-" + hashlib.sha256(b"127.0.0.1:/callback").hexdigest()


def builder_grant(root, *, remove=False):
    value = read_secret(root, root / "builder-token", remove=remove)
    if value.startswith("mbc_"):
        grant = {"issuer": ISSUER, "client_id": LEGACY_CLIENT, "access_token": value}
    else:
        try:
            grant = json.loads(value)
        except ValueError:
            grant = None
    if (not isinstance(grant, dict) or grant.get("issuer") != ISSUER
            or not re.fullmatch(r"melitra-desktop-[a-f0-9]{64}", str(grant.get("client_id")))
            or not re.fullmatch(r"mbc_[A-Za-z0-9_-]{43}", str(grant.get("access_token")))):
        raise ValueError("Invalid saved Builder sign-in. Run melitra login.")
    return grant


def logout():
    try:
        grant = builder_grant(ROOT, remove=True)
    except FileNotFoundError:
        status("Already signed out on this device.")
        return
    try:
        request("/oauth/revoke", {"client_id": grant["client_id"], "token": grant["access_token"]},
                form=True, timeout=10, label="Revoking Builder sign-in")
    except (OSError, RuntimeError, ValueError, HTTPException):
        raise RuntimeError("Signed out on this device. Server revocation is unconfirmed.") from None
    status("Signed out on this device and revoked this Builder sign-in.")


class PlanRequired(InputRequired):
    """A Free account asked for something that needs a paid plan."""
    upgrade_url = UPGRADE_URL


def printable(text, limit=300):
    """Remove control and format characters so server text cannot drive the terminal."""
    text = "".join(c for c in str(text) if not unicodedata.category(c).startswith("C"))
    return text[:limit].strip()


def free_message(status_code, body):
    """Return the server's Free-plan message for a 403 or 429, or None for any other text."""
    prefixes = FREE_MESSAGES.get(status_code)
    try:
        detail = json.loads(body).get("detail") if prefixes else None
    except (ValueError, AttributeError, UnicodeDecodeError):
        return None
    if not isinstance(detail, str):
        return None
    detail = printable(detail)
    return detail if detail.startswith(prefixes) else None


class PublicHTTPError(RuntimeError):
    def __init__(self, status_code, detail, retry_after, upgrade_url=None):
        self.status_code = status_code
        self.detail = detail
        self.retry_after = retry_after
        self.upgrade_url = upgrade_url
        message = f"HTTP {status_code} · {detail}"
        if retry_after and re.fullmatch(r"[0-9]{1,9}", retry_after):
            message += f" Retry after {retry_after} seconds."
        super().__init__(message)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def diagnostics_enabled(root):
    try:
        return (root / "settings" / "diagnostics").read_text(encoding="ascii").strip() == "on"
    except FileNotFoundError:
        return True
    except (OSError, UnicodeError):
        return False


def request(path, body=None, *, token=None, method=None, form=False, label="Contacting Melitra", timeout=450):
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    shared_invoke = token and token.startswith(("amp_trial_", "amp_live_", "amp_plugin_")) and path.endswith("/invoke")
    diagnostics = diagnostics_enabled(ROOT)
    if diagnostics:
        from .updates import VERSION
        headers["User-Agent"] = "Melitra-CLI/" + VERSION
    if shared_invoke and diagnostics:
        try:
            caller = builder_grant(ROOT)["access_token"]
        except FileNotFoundError:
            caller = ""
        if caller.startswith("mbc_"):
            headers["X-Melitra-Caller-Authorization"] = "Bearer " + caller
    data = None
    if body is not None:
        data = urlencode(body).encode() if form else json.dumps(body).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded" if form else "application/json"
    req = Request((API if path.startswith("/v1/") else BUILDER) + path, data, headers, method=method)
    with working(label):
        try:
            with build_opener(NoRedirect).open(req, timeout=timeout) as response:
                return json.load(response)
        except HTTPError as exc:
            try:
                body = exc.read(4096) if exc.code in FREE_MESSAGES or exc.code == 422 else b""
            except (OSError, HTTPException):
                body = b""
            exc.close()
            detail = {
                400: "Check the request and try again.",
                401: "Sign in again with melitra login.",
                403: "Your account does not have access to this action.",
                404: "Resource unavailable.",
                409: "Reload the latest state before retrying.",
                422: "Check the supplied values.",
                429: "Request limit reached.",
                503: "Melitra is temporarily unavailable.",
            }.get(exc.code, "Melitra could not complete the request.")
            if exc.code == 422:
                detail = rejection_detail(body) or detail
            if exc.code == 401 and ((token or "").startswith("mbc_") or path.startswith("/companion-access?")):
                raise SessionExpired("Sign in again with melitra login.") from None
            if exc.code in (401,403) and token and token.startswith("amp_"):
                detail = "Shared access denied. Check the token with the Multi creator."
            if exc.code == 409 and method == "PUT":
                detail = "Studio changed this build. Resume to load the latest revision."
            free = free_message(exc.code, body)
            if free:
                # A Free limit does not lift by waiting, so the message carries no retry delay.
                raise PublicHTTPError(exc.code, free, None, UPGRADE_URL) from None
            raise PublicHTTPError(exc.code, detail, (exc.headers or {}).get("Retry-After")) from None
        except (URLError, HTTPException):
            raise RuntimeError("Could not reach Melitra. Check your connection before retrying.") from None


def rejection_detail(body):
    """Melitra's own reason for a rejected request, such as an input limit. Field lists stay generic."""
    try:
        detail = json.loads(body).get("detail")
    except (ValueError, AttributeError):
        return None
    if not isinstance(detail, str) or not detail.strip():
        return None
    return "".join(ch for ch in detail if ch.isprintable())[:300]


CHECK = "M5 12.5l4.5 4.5L19 7.5"
CROSS = "M7 7l10 10M17 7L7 17"
CALLBACK_PAGES = {
    "signed-in": dict(
        icon=CHECK, title="You’re signed in",
        message="The Melitra CLI has your Builder access. Return to your terminal to continue.",
        terminal_line='<span class="ok">✓</span> Signed in to Melitra Builder',
        terminal_label="Terminal: Signed in to Melitra Builder",
        foot="To close this tab, press ⌘W on Mac or Ctrl+W on Windows or Linux."),
    "declined": dict(
        icon=CROSS, title="Sign-in was cancelled",
        message="The Melitra CLI did not receive access. Nothing was changed.",
        terminal_line='<span class="err">✗</span> Sign-in expired or declined.',
        terminal_label="Terminal: Sign-in expired or declined",
        foot="Run melitra login in your terminal to try again."),
    "invalid": dict(
        icon=CROSS, title="This sign-in link has expired",
        message="It does not match the sign-in your terminal is waiting for.",
        terminal_line='<span class="err">✗</span> Sign-in link not recognised.',
        terminal_label="Terminal: Sign-in link not recognised",
        foot="Run melitra login in your terminal to start a new sign-in."),
}


def callback_page(state, nonce):
    from importlib.resources import files
    from string import Template

    assets = files("melitra").joinpath("templates")
    template = assets.joinpath("callback.html").read_text(encoding="utf-8")
    logo = base64.b64encode(assets.joinpath("logo-square.png").read_bytes()).decode("ascii")
    return Template(template).substitute(CALLBACK_PAGES[state], state=state, nonce=nonce, logo=logo)


def login():
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    result = {}

    class Callback(BaseHTTPRequestHandler):
        # A local client that connects and sends nothing must not hold sign-in past its deadline.
        timeout = 10

        def log_message(self, *args):
            pass

        def do_GET(self):
            url = urlsplit(self.path)
            query = parse_qs(url.query)
            # Refuse DNS-rebound requests that reach the loopback port under another host name.
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.reply(400, "invalid")
                return
            if url.path != "/callback" or query.get("state") != [state] or query.get("iss") != [ISSUER]:
                self.reply(400, "invalid")
                return
            result.update(query)
            self.reply(200, "declined" if query.get("error") else "signed-in")

        def reply(self, code, page):
            nonce = secrets.token_urlsafe(16)
            body = callback_page(page, nonce).encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", f"default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'nonce-{nonce}'; "
                                                        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

    with HTTPServer(("127.0.0.1", 0), Callback) as server:
        redirect = f"http://127.0.0.1:{server.server_port}/callback"
        registration = request("/oauth/register", {"redirect_uris": [redirect],
                               "token_endpoint_auth_method": "none"}, label="Registering browser sign-in")
        common = dict(client_id=registration["client_id"], redirect_uri=redirect,
                      resource=API + "/v1/mcp", scope="builder.author")
        url = ISSUER + "/authorize?" + urlencode(dict(common, response_type="code", state=state,
                                                        code_challenge=challenge, code_challenge_method="S256"))
        status("Opening Melitra in your browser. Sign in to continue.")
        if not webbrowser.open(url):
            status("Open this sign-in link on this computer:")
            status(url)
        deadline = time.monotonic() + 300
        server.timeout = 1
        with working("Waiting for browser sign-in"):
            while not result and time.monotonic() < deadline:
                server.handle_request()
    if result.get("error") or len(result.get("code", [])) != 1:
        raise RuntimeError("Sign-in expired or declined.")
    grant = request("/oauth/token", dict(common, grant_type="authorization_code", code=result["code"][0],
                                         code_verifier=verifier), form=True, label="Completing sign-in")
    if (not isinstance(grant, dict) or not isinstance(grant.get("access_token"), str)
            or not re.fullmatch(r"mbc_[A-Za-z0-9_-]{43}", grant["access_token"])
            or grant.get("scope","builder.author") != "builder.author"):
        raise RuntimeError("Melitra did not grant Builder access.")
    save_secret(ROOT, ROOT / "builder-token", json.dumps({
        "access_token": grant["access_token"], "issuer": ISSUER, "client_id": common["client_id"],
    }))


def api(path, *args, **kwargs):
    try:
        token = builder_grant(ROOT)["access_token"]
    except FileNotFoundError:
        token = ""
    if token:
        try:
            return request(path, *args, token=token, **kwargs)
        except SessionExpired:
            if path not in ("/v1/studio/access?stage=login", "/companion-access?stage=login"):
                raise
            status("Your Builder session expired.")
    if path not in ("/v1/studio/access?stage=login", "/companion-access?stage=login"):
        raise SessionExpired("Run melitra login to resume.")
    if scripted():
        raise SessionExpired("Run melitra login in an interactive terminal first.")
    login()
    return request(path, token=builder_grant(ROOT)["access_token"], **kwargs)


def credits(cost=0):
    balance = api("/v1/studio/credits", label="Checking credits")
    remaining = balance["remaining"]
    used = balance["used"]
    limit = balance.get("limit", used + remaining)
    free = free_plan(balance)
    emit("credits", used=used, remaining=remaining, limit=limit, next_cost=cost, **free)
    status(paint("Credits  ", GOLD) + f"{used} used · {remaining} left")
    if free:
        status(free_line(free, limit))
    if enabled() and limit:
        status(meter(used, limit, min(50, shutil.get_terminal_size().columns - 2), projected=cost))
    if cost and cost <= remaining:
        unit = "credit" if cost == 1 else "credits"
        status(paint(f"Next  {cost} {unit} · {remaining-cost} left after", PURPLE))
    if remaining < cost:
        raise RuntimeError(f"This step needs {cost} credits. You have {remaining}.")
    return {**balance, **free}


def free_plan(balance):
    """Return the Free plan fields for output, with the upgrade link built from this CLI's origin."""
    if balance.get("plan") != "free":
        return {}
    plan = {"plan": "free", "upgrade_url": UPGRADE_URL}
    expires = balance.get("expires_at_ms")
    if isinstance(expires, int) and not isinstance(expires, bool):
        plan["expires_at_ms"] = expires
    return plan


def free_line(plan, limit, now=None):
    parts = [f"Free plan · {limit} credits"]
    if "expires_at_ms" in plan:
        seconds = plan["expires_at_ms"] / 1000
        now = time.time() if now is None else now
        days = max(0, -int((now - seconds) // 86400))
        try:
            local = datetime.fromtimestamp(seconds)
            end = f"{local.day} {local:%b %Y}"
        except (OverflowError, OSError, ValueError):
            end = None
        if end:
            parts.append(f"ends {end} ({days} {'day' if days == 1 else 'days'} left)")
    parts.append("Upgrade: " + plan["upgrade_url"])
    return " · ".join(parts)
