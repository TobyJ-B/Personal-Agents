"""Shared helpers for the swe-job-agent scripts.

Pure standard library. All paths are resolved relative to the project root
(the parent of this scripts/ directory) so the scripts work from any cwd.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent.parent

JOBS_FILE = ROOT / "jobs" / "jobs.json"
DISCOVERED_FILE = ROOT / "applications" / "discovered.json"
PREPARED_FILE = ROOT / "applications" / "prepared.json"
APPLIED_FILE = ROOT / "applications" / "applied.json"
REJECTED_FILE = ROOT / "applications" / "rejected.json"
ACCOUNTS_FILE = ROOT / "accounts" / "accounts.json"

APPLICATION_FILES = {
    "discovered": DISCOVERED_FILE,
    "prepared": PREPARED_FILE,
    "awaiting_approval": PREPARED_FILE,  # lives alongside prepared until submitted
    "submitted": APPLIED_FILE,
    "rejected": REJECTED_FILE,
}

ALL_DATA_FILES = [JOBS_FILE, DISCOVERED_FILE, PREPARED_FILE, APPLIED_FILE, REJECTED_FILE]

CONFIG_FILE = ROOT / "config.json"

# Placeholders shipped in config.json. `track.py validate` fails while these are
# still in place, so an unconfigured checkout cannot quietly apply to anything.
PLACEHOLDER_EMAIL = "fill-me-in@example.com"
PLACEHOLDER_NAME = "FILL ME IN"


def load_config() -> dict:
    """Read config.json. Missing or malformed config yields the placeholders
    rather than an exception, so `validate` can report it as a setup problem."""
    try:
        with CONFIG_FILE.open("r", encoding="utf-8") as fh:
            cfg = json.load(fh)
    except (OSError, ValueError):
        cfg = {}
    if not isinstance(cfg, dict):
        cfg = {}
    cfg.setdefault("candidate_name", PLACEHOLDER_NAME)
    cfg.setdefault("canonical_email", PLACEHOLDER_EMAIL)
    cfg.setdefault("target_year", 2027)
    sa = cfg.get("standing_approval")
    if not isinstance(sa, dict):
        sa = {}
    sa.setdefault("granted", False)
    sa.setdefault("text", "")
    sa.setdefault("date", "")
    cfg["standing_approval"] = sa
    return cfg


CONFIG = load_config()
CANDIDATE_NAME = CONFIG["candidate_name"]
CANONICAL_EMAIL = CONFIG["canonical_email"].strip().lower()
TARGET_YEAR = CONFIG["target_year"]
STANDING_APPROVAL = CONFIG["standing_approval"]


def config_problems() -> list[str]:
    """Setup problems that must be fixed before the agent applies to anything."""
    out = []
    if not CONFIG_FILE.exists():
        out.append("config.json is missing - copy it from the template and fill it in")
    if CANONICAL_EMAIL == PLACEHOLDER_EMAIL or not CANONICAL_EMAIL:
        out.append("config.json: canonical_email is still the placeholder - set your real application address")
    if CANDIDATE_NAME == PLACEHOLDER_NAME or not CANDIDATE_NAME.strip():
        out.append("config.json: candidate_name is still the placeholder")
    return out


# --------------------------------------------------------------------------- #
# JSON I/O
# --------------------------------------------------------------------------- #

def load_json(path: Path, default=None):
    if not path.exists():
        return [] if default is None else default
    with path.open("r", encoding="utf-8") as fh:
        text = fh.read().strip()
    if not text:
        return [] if default is None else default
    return json.loads(text)


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    tmp.replace(path)


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


# --------------------------------------------------------------------------- #
# Normalisation
# --------------------------------------------------------------------------- #

# Query params that never identify a job, only how you got there.
_TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "ref", "refid", "trk", "trackingid", "tracking_id", "src", "source",
    "gh_src", "lever-source", "lever-origin", "originalsubdomain",
    "position", "pagenum", "fbclid", "gclid", "mc_cid", "mc_eid", "s", "ss",
}

_LINKEDIN_VIEW = re.compile(r"/jobs/view/(?:[^/]*?-)?(\d+)")


def normalize_url(url: str | None) -> str:
    """Canonical form of a job URL for duplicate detection.

    - lower-cases scheme/host, strips 'www.' and mobile prefixes
    - removes tracking query params, sorts the rest
    - removes fragments and trailing slashes
    - LinkedIn: /jobs/view/<slug>-<id> and ?currentJobId=<id> both map to
      linkedin.com/jobs/view/<id>
    """
    if not url:
        return ""
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    parts = urlsplit(url)
    host = parts.netloc.lower()
    for prefix in ("www.", "m.", "uk.", "en-gb."):
        if host.startswith(prefix):
            host = host[len(prefix):]
    path = re.sub(r"/+$", "", parts.path) or ""
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=False)
             if k.lower() not in _TRACKING_PARAMS]

    if host.endswith("linkedin.com"):
        job_id = None
        m = _LINKEDIN_VIEW.search(path)
        if m:
            job_id = m.group(1)
        else:
            for k, v in query:
                if k == "currentJobId" and v.isdigit():
                    job_id = v
                    break
        if job_id:
            return f"https://linkedin.com/jobs/view/{job_id}"

    query.sort()
    return urlunsplit(("https", host, path, urlencode(query), ""))


_ROLE_NOISE = re.compile(
    r"\b(20\d\d|summer|winter|spring|autumn|fall|uk|united kingdom|london|"
    r"manchester|edinburgh|cambridge|bristol|brighton|oxford|remote|hybrid|"
    r"internship|intern|placement|industrial|programme|program|scheme|"
    r"m/f/d|f/m/d|and|the|a|an|of|for|in|at|to)\b"
)


def normalize_role(role: str | None) -> str:
    """Lower-case, strip punctuation, seasons, years, locations and filler words.

    'Software Engineering Intern - Summer 2027 (London)' -> 'software engineering'
    Note: 'intern'/'placement' are deliberately stripped so that the same
    role posted as Intern vs Internship collapses; company+role dedupe is a
    *second* signal after URL, so this is acceptable.
    """
    if not role:
        return ""
    s = role.lower()
    s = re.sub(r"[^a-z0-9+#/ ]+", " ", s)
    s = _ROLE_NOISE.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip()
    # light stemming so "engineer/engineering", "developer/development" collapse
    s = " ".join(_ROLE_STEMS.get(w, w) for w in s.split())
    return s


_ROLE_STEMS = {
    "engineering": "engineer", "engineers": "engineer",
    "development": "developer", "developing": "developer", "developers": "developer",
    "programming": "programmer", "programmers": "programmer",
    "technologist": "technology", "sciences": "science",
}


_COMPANY_SUFFIX = re.compile(r"\b(ltd|limited|plc|inc|llc|llp|uk|group|holdings|technologies|technology|labs)\b\.?")


def normalize_company(company: str | None) -> str:
    if not company:
        return ""
    s = company.lower()
    s = re.sub(r"[^a-z0-9& ]+", " ", s)
    s = _COMPANY_SUFFIX.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


# --------------------------------------------------------------------------- #
# IDs
# --------------------------------------------------------------------------- #

def _digest(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def job_id(url: str | None, company: str | None = None, role: str | None = None) -> str:
    """Stable id. Prefers the normalised URL; falls back to company+role."""
    key = normalize_url(url)
    if not key:
        key = f"{normalize_company(company)}|{normalize_role(role)}"
    return "job_" + _digest(key)


def app_id_for(jid: str) -> str:
    return "app_" + jid.removeprefix("job_")


# --------------------------------------------------------------------------- #
# Lookups
# --------------------------------------------------------------------------- #

def iter_all_records():
    """Yield (file_path, record) for every job and application record."""
    for path in ALL_DATA_FILES:
        for rec in load_json(path):
            yield path, rec


def find_job(jid: str) -> dict | None:
    for rec in load_json(JOBS_FILE):
        if rec.get("id") == jid:
            return rec
    return None


def find_application(app_or_job_id: str):
    """Return (file_path, record) for an application, searching all state files."""
    target = app_or_job_id
    if target.startswith("job_"):
        target = app_id_for(target)
    for path in (DISCOVERED_FILE, PREPARED_FILE, APPLIED_FILE, REJECTED_FILE):
        for rec in load_json(path):
            if rec.get("id") == target or rec.get("job_id") == app_or_job_id:
                return path, rec
    return None, None
