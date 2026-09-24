#!/usr/bin/env python3
"""Least-privilege Gmail verification-email reader for the application workflow.

What it does
  * OAuth 2.0 "installed app" flow with PKCE, scope **gmail.readonly only**.
    First run opens Google's normal consent page in a browser; the candidate signs in
    and approves it by hand. Nothing about Google login/MFA is automated.
  * Verifies the authorised mailbox is the canonical application address and
    refuses to proceed otherwise.
  * Runs ONE narrow Gmail search for recent verification / application
    messages, reads the newest match, and prints only: sender, subject, date,
    and the extracted verification URL(s) / code(s). Bodies are never printed.
  * Read-only. It cannot send, delete, label or modify mail: the token it
    holds does not have those rights.

Where secrets live (never inside the repository)
  ~/.config/swe-job-agent/gmail_client_secret.json   OAuth client (from Google Cloud Console, "Desktop app")
  ~/.config/swe-job-agent/gmail_token.json           refresh/access token written by `auth` (mode 0600)

Standard library only - no third-party packages.

Usage
  python3 scripts/email_verify.py auth                     # one-time consent (re-run if the token expires)
  python3 scripts/email_verify.py test                     # checks setup; touches no mail content
  python3 scripts/email_verify.py find [--from greenhouse.io] [--subject verify] [--minutes 30] [--json]
  python3 scripts/email_verify.py find ... --dry-run       # list matching headers only, no bodies
  python3 scripts/email_verify.py revoke                   # delete the local token (and revoke it at Google)
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import os
import re
import secrets
import socket
import stat
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from common import CANONICAL_EMAIL  # single source of truth: config.json

SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
FORBIDDEN_SCOPE_WORDS = ("modify", "send", "compose", "insert", "labels", "settings", "mail.google.com")

CONFIG_DIR = Path(os.environ.get("SWE_JOB_AGENT_CONFIG", Path.home() / ".config" / "swe-job-agent"))
CLIENT_FILE = CONFIG_DIR / "gmail_client_secret.json"
TOKEN_FILE = CONFIG_DIR / "gmail_token.json"

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
GMAIL_API = "https://gmail.googleapis.com/gmail/v1/users/me"

# Only messages that plausibly belong to the job-application workflow.
DEFAULT_SUBJECT_TERMS = ("verify", "verification", "confirm", "activate", "activation",
                         "one-time", "passcode", "security code", "sign-in", "login",
                         "application", "account", "welcome", "magic link")
DEFAULT_SENDER_TERMS = ("noreply", "no-reply", "no_reply", "donotreply", "notifications",
                        "greenhouse.io", "lever.co", "myworkday.com", "workday.com", "linkedin.com",
                        "indeed.com", "wellfound.com", "smartrecruiters.com", "ashbyhq.com",
                        "successfactors.com", "icims.com", "teamtailor.com", "workable.com")

_URL_RE = re.compile(r"https?://[^\s<>\"')\]]+", re.I)
_URL_KEYWORDS = re.compile(r"(verif|confirm|activat|validat|token=|code=|magic|signin|sign-in|login|"
                           r"auth|invite|invitation|register|onboard|setup|set-?password|welcome|accept)", re.I)
_CODE_RE = re.compile(r"(?:code|passcode|pin|otp|password)\D{0,40}?\b([A-Z0-9]{4,8})\b|\b(\d{6})\b", re.I)


class EmailVerifyError(Exception):
    pass


# --------------------------------------------------------------------------- #
# Secret storage
# --------------------------------------------------------------------------- #

def _ensure_config_dir() -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(CONFIG_DIR, stat.S_IRWXU)


def _load_client() -> dict:
    if not CLIENT_FILE.exists():
        raise EmailVerifyError(
            f"missing {CLIENT_FILE}\n"
            "Create an OAuth client (type: Desktop app) in Google Cloud Console with the Gmail API enabled,\n"
            "download its JSON and save it at that path. See docs/runbook.md -> Email verification.")
    if stat.S_IMODE(CLIENT_FILE.stat().st_mode) & 0o077:
        os.chmod(CLIENT_FILE, 0o600)  # the download from Google Console is usually 644
    data = json.loads(CLIENT_FILE.read_text())
    cfg = data.get("installed") or data.get("web")
    if not cfg or "client_id" not in cfg:
        raise EmailVerifyError(f"{CLIENT_FILE} is not a Google OAuth client JSON (expected an 'installed' block)")
    if "web" in data and "installed" not in data:
        raise EmailVerifyError("OAuth client must be of type 'Desktop app', not 'Web application'")
    return cfg


def _write_secret_file(path: Path, data: dict) -> None:
    _ensure_config_dir()
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        json.dump(data, fh)
    os.chmod(tmp, 0o600)
    tmp.replace(path)


def _load_token() -> dict | None:
    if not TOKEN_FILE.exists():
        return None
    mode = stat.S_IMODE(TOKEN_FILE.stat().st_mode)
    if mode & 0o077:
        os.chmod(TOKEN_FILE, 0o600)
    return json.loads(TOKEN_FILE.read_text())


def _check_scope(scope_str: str) -> None:
    scopes = set((scope_str or "").split())
    if scopes != {SCOPE}:
        raise EmailVerifyError(f"token scope is {sorted(scopes) or 'empty'}; only {SCOPE} is permitted. "
                               "Run `email_verify.py revoke` then `auth` again.")
    for w in FORBIDDEN_SCOPE_WORDS:
        if w in scope_str:
            raise EmailVerifyError(f"forbidden scope granted ({w}); revoke immediately")


# --------------------------------------------------------------------------- #
# HTTP helpers (never log bodies or tokens)
# --------------------------------------------------------------------------- #

def _post_form(url: str, fields: dict) -> dict:
    body = urllib.parse.urlencode(fields).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        err = {}
        try:
            err = json.loads(e.read().decode())
        except Exception:
            pass
        raise EmailVerifyError(f"{url.split('/')[2]} returned HTTP {e.code}: "
                               f"{err.get('error', '')} {err.get('error_description', '')}".strip())


def _get_json(url: str, access_token: str) -> dict:
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {access_token}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = json.loads(e.read().decode()).get("error", {}).get("message", "")
        except Exception:
            pass
        raise EmailVerifyError(f"Gmail API HTTP {e.code} for {url.split('?')[0].rsplit('/', 1)[-1]}: {detail}")


# --------------------------------------------------------------------------- #
# OAuth: installed-app flow with loopback redirect + PKCE
# --------------------------------------------------------------------------- #

class _Catcher(BaseHTTPRequestHandler):
    result: dict = {}
    expected_state: str = ""

    def do_GET(self):  # noqa: N802
        qs = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        if qs.get("state", [""])[0] != self.expected_state:
            self.send_response(400); self.end_headers(); self.wfile.write(b"state mismatch"); return
        if "code" in qs:
            _Catcher.result = {"code": qs["code"][0]}
            msg = "Authorisation received. You can close this tab and return to the terminal."
        else:
            _Catcher.result = {"error": qs.get("error", ["unknown"])[0]}
            msg = "Authorisation failed or was denied. Return to the terminal."
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(f"<html><body style='font-family:sans-serif'><p>{html.escape(msg)}</p></body></html>".encode())

    def log_message(self, *_):  # silence - the URL contains the auth code
        pass


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def cmd_auth(args) -> int:
    client = _load_client()
    port = _free_port()
    redirect = f"http://127.0.0.1:{port}/"
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(24)
    params = {
        "client_id": client["client_id"],
        "redirect_uri": redirect,
        "response_type": "code",
        "scope": SCOPE,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "false",
        "login_hint": CANONICAL_EMAIL,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    url = AUTH_URL + "?" + urllib.parse.urlencode(params)

    _Catcher.expected_state = state
    _Catcher.result = {}
    server = HTTPServer(("127.0.0.1", port), _Catcher)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    print("Opening Google's consent page. Sign in as", CANONICAL_EMAIL, "and approve READ-ONLY Gmail access.")
    print("If no browser opens, paste this URL into one:\n  " + url)
    if not args.no_browser:
        webbrowser.open(url)
    deadline = time.time() + 300
    while not _Catcher.result and time.time() < deadline:
        time.sleep(0.25)
    server.shutdown()
    if not _Catcher.result:
        raise EmailVerifyError("timed out waiting for authorisation (5 minutes)")
    if "error" in _Catcher.result:
        raise EmailVerifyError(f"authorisation not granted: {_Catcher.result['error']}")

    tok = _post_form(TOKEN_URL, {
        "client_id": client["client_id"],
        "client_secret": client.get("client_secret", ""),
        "code": _Catcher.result["code"],
        "code_verifier": verifier,
        "grant_type": "authorization_code",
        "redirect_uri": redirect,
    })
    _Catcher.result = {}  # drop the auth code
    _check_scope(tok.get("scope", ""))
    if "refresh_token" not in tok:
        raise EmailVerifyError("Google did not return a refresh token; run `revoke` and `auth` again")

    stored = {
        "refresh_token": tok["refresh_token"],
        "access_token": tok.get("access_token"),
        "expires_at": time.time() + int(tok.get("expires_in", 0)) - 60,
        "scope": tok["scope"],
        "client_id": client["client_id"],
    }
    _write_secret_file(TOKEN_FILE, stored)

    email = _profile_email(stored["access_token"])
    if email.lower() != CANONICAL_EMAIL:
        TOKEN_FILE.unlink(missing_ok=True)
        _revoke_remote(tok["refresh_token"])
        raise EmailVerifyError(f"authorised mailbox is {email}, not {CANONICAL_EMAIL}; token discarded. "
                               "Sign in with the canonical application account.")
    print(f"Authorised {email} with scope gmail.readonly. Token stored at {TOKEN_FILE} (mode 600).")
    return 0


def _access_token() -> str:
    tok = _load_token()
    if not tok:
        raise EmailVerifyError("not authorised yet - run `python3 scripts/email_verify.py auth`")
    _check_scope(tok.get("scope", ""))
    if tok.get("access_token") and time.time() < tok.get("expires_at", 0):
        return tok["access_token"]
    client = _load_client()
    fresh = _post_form(TOKEN_URL, {
        "client_id": client["client_id"],
        "client_secret": client.get("client_secret", ""),
        "refresh_token": tok["refresh_token"],
        "grant_type": "refresh_token",
    })
    if fresh.get("scope"):
        _check_scope(fresh["scope"])
    tok["access_token"] = fresh["access_token"]
    tok["expires_at"] = time.time() + int(fresh.get("expires_in", 3600)) - 60
    _write_secret_file(TOKEN_FILE, tok)
    return tok["access_token"]


def _revoke_remote(token: str) -> None:
    try:
        _post_form(REVOKE_URL, {"token": token})
    except EmailVerifyError:
        pass  # already invalid


def cmd_revoke(_args) -> int:
    tok = _load_token()
    if tok:
        _revoke_remote(tok.get("refresh_token", ""))
        TOKEN_FILE.unlink(missing_ok=True)
        print("token revoked at Google and deleted locally")
    else:
        print("no token stored")
    return 0


# --------------------------------------------------------------------------- #
# Gmail (read-only)
# --------------------------------------------------------------------------- #

def _profile_email(access_token: str) -> str:
    return _get_json(f"{GMAIL_API}/profile", access_token).get("emailAddress", "")


def _build_query(sender: str | None, subject: str | None, minutes: int, anywhere: bool = False) -> str:
    # `after:` takes epoch seconds and is exact; `newer_than:Nm` would mean N *months*.
    since = int(time.time()) - minutes * 60
    parts = [f"to:{CANONICAL_EMAIL}", f"after:{since}"]
    if sender:
        parts.append(f"from:{sender}")
    else:
        parts.append("from:(" + " OR ".join(DEFAULT_SENDER_TERMS) + ")")
    if subject:
        parts.append(f'subject:"{subject}"' if " " in subject else f"subject:{subject}")
    else:
        parts.append("subject:(" + " OR ".join(f'"{t}"' if " " in t else t for t in DEFAULT_SUBJECT_TERMS) + ")")
    parts.append("-category:promotions")
    if anywhere:
        parts.append("in:anywhere")  # include Spam (verification mail often lands there)
    return " ".join(parts)


def _header(msg: dict, name: str) -> str:
    for h in msg.get("payload", {}).get("headers", []):
        if h.get("name", "").lower() == name.lower():
            return h.get("value", "")
    return ""


def _walk_parts(payload: dict):
    if "parts" in payload:
        for p in payload["parts"]:
            yield from _walk_parts(p)
    else:
        yield payload


def _body_text(msg: dict) -> str:
    texts = []
    for part in _walk_parts(msg.get("payload", {})):
        data = part.get("body", {}).get("data")
        if not data:
            continue
        raw = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode("utf-8", "replace")
        mime = part.get("mimeType", "")
        if mime == "text/html":
            # verification links are often only inside anchors: collect hrefs before stripping tags
            hrefs = [html.unescape(h) for h in re.findall(r'href=["\']([^"\']+)["\']', raw, flags=re.I)]
            raw = html.unescape(re.sub(r"<[^>]+>", " ", raw))
            raw += "\n" + "\n".join(hrefs)
        texts.append(raw)
    return "\n".join(texts)


def _extract(text: str) -> dict:
    urls = []
    for u in _URL_RE.findall(text):
        u = u.rstrip(".,;:")
        if _URL_KEYWORDS.search(u) and "unsubscribe" not in u.lower() and u not in urls:
            urls.append(u)
    codes = []
    for m in _CODE_RE.finditer(text):
        c = m.group(1) or m.group(2)
        if c and c not in codes and not c.isalpha():
            codes.append(c)
    # A code standing alone on its own line (Greenhouse-style 8-char codes, may be letters only
    # or split by spaces/dashes). Only counted when the mail talks about a code at all.
    if re.search(r"\b(security|verification|one-time)\s+code\b|\bcode\b", text, re.I):
        for line in text.splitlines():
            t = line.strip()
            m = re.fullmatch(r"([A-Za-z0-9]{2,4}(?:[\s-]?[A-Za-z0-9]{2,4}){1,3})", t)
            if m:
                c = re.sub(r"[\s-]", "", m.group(1))
                if 6 <= len(c) <= 10 and c not in codes and not c.isdigit() or (c.isdigit() and 6 <= len(c) <= 8 and c not in codes):
                    codes.append(c)
    return {"urls": urls[:5], "codes": codes[:3]}


def cmd_find(args) -> int:
    token = _access_token()
    email = _profile_email(token)
    if email.lower() != CANONICAL_EMAIL:
        raise EmailVerifyError(f"token belongs to {email}, not {CANONICAL_EMAIL}; run `revoke` then `auth`")

    q = _build_query(args.sender, args.subject, args.minutes, args.anywhere)
    listing = _get_json(f"{GMAIL_API}/messages?" + urllib.parse.urlencode({"q": q, "maxResults": args.limit}), token)
    ids = [m["id"] for m in listing.get("messages", [])]
    out = {"query": q, "matches": len(ids), "messages": []}

    for mid in ids:
        fmt = "metadata" if args.dry_run else "full"
        params = {"format": fmt}
        url = f"{GMAIL_API}/messages/{mid}?" + urllib.parse.urlencode(params)
        if args.dry_run:
            url += "&metadataHeaders=From&metadataHeaders=Subject&metadataHeaders=Date"
        msg = _get_json(url, token)
        entry = {
            "id": mid,
            "from": _header(msg, "From"),
            "subject": _header(msg, "Subject"),
            "date": _header(msg, "Date"),
        }
        if not args.dry_run:
            entry.update(_extract(_body_text(msg)))
            if not args.all:
                out["messages"].append(entry)
                break  # newest match only
        out["messages"].append(entry)

    if args.json:
        print(json.dumps(out, indent=2))
    else:
        print(f"query: {q}")
        print(f"{out['matches']} matching message(s) in the last {args.minutes} min" + (" (dry run: headers only)" if args.dry_run else ""))
        for m in out["messages"]:
            print(f"- {m['date']} | {m['from']} | {m['subject']}")
            for u in m.get("urls", []):
                print(f"    URL:  {u}")
            for c in m.get("codes", []):
                print(f"    CODE: {c}")
            if not args.dry_run and not m.get("urls") and not m.get("codes"):
                print("    (no verification link or code found in this message)")
    return 0 if ids else 1


def cmd_test(args) -> int:
    """Check setup without touching message contents."""
    ok = True

    def line(status, msg):
        nonlocal ok
        ok = ok and status
        print(("PASS " if status else "FAIL ") + msg)

    line(CLIENT_FILE.exists(), f"client secret present at {CLIENT_FILE}")
    if CLIENT_FILE.exists():
        try:
            _load_client(); line(True, "client secret is a Desktop-app OAuth client")
        except EmailVerifyError as e:
            line(False, str(e))
    repo = Path(__file__).resolve().parent.parent
    leaked = [p for p in repo.rglob("*.json") if re.search(r"(token|client_secret|credential)", p.name, re.I)
              and ".playwright" not in p.parts and ".git" not in p.parts]
    line(not leaked, "no token/credential JSON inside the repository" + (f": {leaked}" if leaked else ""))
    tok = _load_token()
    line(tok is not None, f"token present at {TOKEN_FILE}")
    if tok:
        line(stat.S_IMODE(TOKEN_FILE.stat().st_mode) == 0o600, "token file mode is 600")
        try:
            _check_scope(tok.get("scope", "")); line(True, "granted scope is exactly gmail.readonly")
        except EmailVerifyError as e:
            line(False, str(e))
        try:
            at = _access_token()
            email = _profile_email(at)
            line(email.lower() == CANONICAL_EMAIL, f"authorised mailbox is {email}")
            q = _build_query(None, None, args.minutes)
            listing = _get_json(f"{GMAIL_API}/messages?" + urllib.parse.urlencode({"q": q, "maxResults": 5}), at)
            n = len(listing.get("messages", []))
            line(True, f"read-only search works: {n} candidate message(s) in the last {args.minutes} min (headers/bodies not fetched)")
        except EmailVerifyError as e:
            line(False, f"API check: {e}")
    else:
        print("     run `python3 scripts/email_verify.py auth` to authorise")
    print("RESULT:", "ready" if ok else "not ready")
    return 0 if ok else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("auth", help="one-time browser consent (gmail.readonly)")
    a.add_argument("--no-browser", action="store_true", help="print the URL instead of opening a browser")
    a.set_defaults(fn=cmd_auth)
    t = sub.add_parser("test", help="validate setup; fetches no message content")
    t.add_argument("--minutes", type=int, default=1440)
    t.set_defaults(fn=cmd_test)
    f = sub.add_parser("find", help="find the newest verification message and extract link/code")
    f.add_argument("--from", dest="sender", help="sender hint, e.g. greenhouse.io")
    f.add_argument("--subject", help="subject hint, e.g. verify")
    f.add_argument("--minutes", type=int, default=30, help="look-back window (default 30)")
    f.add_argument("--limit", type=int, default=5, help="max candidates to list (default 5)")
    f.add_argument("--all", action="store_true", help="extract from every candidate, not just the newest")
    f.add_argument("--dry-run", action="store_true", help="list matching headers only; do not read bodies")
    f.add_argument("--anywhere", action="store_true", help="also search Spam/Trash (Gmail excludes them by default)")
    f.add_argument("--json", action="store_true")
    f.set_defaults(fn=cmd_find)
    r = sub.add_parser("revoke", help="revoke and delete the stored token")
    r.set_defaults(fn=cmd_revoke)
    args = p.parse_args(argv)
    try:
        return args.fn(args)
    except EmailVerifyError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
