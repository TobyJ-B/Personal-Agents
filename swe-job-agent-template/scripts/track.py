#!/usr/bin/env python3
"""Application state machine and tracker.

State files (an application lives in exactly one):
  applications/discovered.json   status = discovered
  applications/prepared.json     status = prepared | awaiting_approval
  applications/applied.json      status = submitted
  applications/rejected.json     status = rejected

Transitions:
  discovered -> prepared -> awaiting_approval -> submitted
  any        -> rejected

`submit` is deliberately strict: it refuses unless BOTH the candidate's literal
approval words AND the site's confirmation text are supplied. The script
cannot click anything - it only records what the agent did after approval.

Usage
-----
  python3 scripts/track.py add-job   --file job.json | < job.json     # add job(s) to jobs.json (dedupes)
  python3 scripts/track.py discover  JOB_ID                            # create application record
  python3 scripts/track.py prepare   JOB_ID --file prepared.json       # answers / cv / uncertainties
  python3 scripts/track.py await     JOB_ID                            # mark awaiting_approval + print gate
  python3 scripts/track.py gate      JOB_ID                            # print the human submission gate
  python3 scripts/track.py submit    JOB_ID --approval-text "Submit it" --confirmation "..." [--reference R]
  python3 scripts/track.py submit    JOB_ID --standing-approval --confirmation "..."   (flag-free records only)
  python3 scripts/track.py reject    JOB_ID --reason "..."
  python3 scripts/track.py show      JOB_ID
  python3 scripts/track.py status
  python3 scripts/track.py validate
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from common import (
    ACCOUNTS_FILE, CANONICAL_EMAIL, ALL_DATA_FILES, APPLIED_FILE, DISCOVERED_FILE, JOBS_FILE,
    STANDING_APPROVAL, config_problems,
    PREPARED_FILE, REJECTED_FILE, ROOT, app_id_for, find_application, find_job,
    job_id, load_json, now_iso, save_json,
)

STATES = ["discovered", "prepared", "awaiting_approval", "submitted", "rejected"]
FILE_FOR = {
    "discovered": DISCOVERED_FILE,
    "prepared": PREPARED_FILE,
    "awaiting_approval": PREPARED_FILE,
    "submitted": APPLIED_FILE,
    "rejected": REJECTED_FILE,
}
ALLOWED = {
    "discovered": {"prepared", "rejected"},
    "prepared": {"awaiting_approval", "rejected", "prepared"},
    "awaiting_approval": {"submitted", "rejected", "prepared"},
    "submitted": set(),
    "rejected": set(),
}

# The candidate's approval must be a short, specific phrase about *this* application.
_APPROVAL_OK = re.compile(r"\b(submit|apply|send it|go ahead)\b", re.I)
_APPROVAL_GENERIC = re.compile(r"\b(jobs|good ones|all of them|everything|any|find)\b", re.I)

# Standing approval is OFF until the candidate grants it in config.json by setting
# standing_approval.granted to true and recording their own literal words and the date.
# Even once granted it covers ONLY applications whose prepared record has no
# uncertainties and no missing_information; anything flagged still needs a
# per-application approval phrase. Revocable at any time by setting granted back to false.
_STANDING_APPROVAL_GRANTED = bool(STANDING_APPROVAL.get("granted"))
_STANDING_APPROVAL_TEXT = STANDING_APPROVAL.get("text", "")
_STANDING_APPROVAL_DATE = STANDING_APPROVAL.get("date", "")

CV_PATH = ROOT / "profile" / "cv.pdf"
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


class TrackError(Exception):
    pass


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #

def _read_input(path: str | None):
    raw = open(path, encoding="utf-8").read() if path else sys.stdin.read()
    return json.loads(raw)


def _remove_from(path: Path, app_id: str):
    recs = load_json(path)
    keep = [r for r in recs if r.get("id") != app_id]
    if len(keep) != len(recs):
        save_json(path, keep)


def _upsert(path: Path, rec: dict):
    recs = load_json(path)
    recs = [r for r in recs if r.get("id") != rec["id"]]
    recs.append(rec)
    save_json(path, recs)


def _set_job_status(jid: str, status: str, note: str | None = None):
    jobs = load_json(JOBS_FILE)
    for j in jobs:
        if j.get("id") == jid:
            j["status"] = status
            j["last_updated"] = now_iso()
            if note:
                j["notes"] = (j.get("notes", "") + ("\n" if j.get("notes") else "") + note)
    save_json(JOBS_FILE, jobs)


def _transition(app: dict, new_status: str, note: str = ""):
    cur = app.get("status")
    if new_status not in ALLOWED.get(cur, set()):
        raise TrackError(f"illegal transition {cur} -> {new_status} for {app['id']}")
    old_file = FILE_FOR[cur]
    new_file = FILE_FOR[new_status]
    app["status"] = new_status
    app.setdefault("history", []).append({"at": now_iso(), "status": new_status, "note": note})
    if old_file != new_file:
        _remove_from(old_file, app["id"])
    _upsert(new_file, app)
    _set_job_status(app["job_id"], new_status)


def _load_app(ident: str) -> dict:
    _, app = find_application(ident)
    if not app:
        raise TrackError(f"no application for {ident} (run `track.py discover {ident}` first)")
    return app


# --------------------------------------------------------------------------- #
# commands
# --------------------------------------------------------------------------- #

def cmd_add_job(args):
    from dedupe import Index  # local import: keeps common.py dependency-free
    data = _read_input(args.file)
    incoming = data if isinstance(data, list) else [data]
    jobs = load_json(JOBS_FILE)
    idx = Index()
    added, skipped = [], []
    for j in incoming:
        for k in ("company", "role", "url"):
            if not j.get(k):
                raise TrackError(f"job missing required field '{k}': {json.dumps(j)[:120]}")
        jid = job_id(j["url"], j["company"], j["role"])
        hits = idx.matches(j["url"], j["company"], j["role"])
        if hits or any(x.get("id") == jid for x in jobs):
            skipped.append((jid, j["company"], j["role"], [h["signal"] for h in hits] or ["id"]))
            continue
        j["id"] = jid
        j.setdefault("source", "other")
        j.setdefault("location", "")
        j.setdefault("description", "")
        j.setdefault("posted", None)
        j.setdefault("deadline", None)
        j.setdefault("score", None)
        j.setdefault("score_breakdown", None)
        j.setdefault("notes", "")
        j.setdefault("status", "new")
        j["first_seen"] = j.get("first_seen") or now_iso()
        j["last_updated"] = now_iso()
        jobs.append(j)
        added.append(j)
        idx.add(j, "jobs/jobs.json")  # catch repeats within this batch
    save_json(JOBS_FILE, jobs)
    for j in added:
        print(f"ADDED   {j['id']}  {j['company']} - {j['role']}")
    for jid, c, r, why in skipped:
        print(f"SKIPPED {jid}  {c} - {r}  (duplicate via {', '.join(why)})")
    print(f"{len(added)} added, {len(skipped)} skipped, {len(jobs)} total")
    return 0


def cmd_discover(args):
    job = find_job(args.job_id)
    if not job:
        raise TrackError(f"no job {args.job_id} in jobs.json")
    if job.get("status") == "rejected" and not args.force:
        raise TrackError(f"job {args.job_id} is rejected ({job.get('hard_reject_reasons')}); use --force to override")
    path, existing = find_application(args.job_id)
    if existing:
        raise TrackError(f"application already exists: {existing['id']} in {path.name} (status {existing['status']})")
    app = {
        "id": app_id_for(job["id"]),
        "job_id": job["id"],
        "company": job["company"],
        "role": job["role"],
        "url": job["url"],
        "location": job.get("location", ""),
        "score": job.get("score"),
        "status": "discovered",
        "cv": None,
        "account": None,
        "answers": [],
        "uncertainties": list(job.get("flags", [])),
        "missing_information": [],
        "approval": None,
        "submitted_at": None,
        "confirmation": None,
        "reference_number": None,
        "rejection_reason": None,
        "notes": "",
        "history": [{"at": now_iso(), "status": "discovered", "note": args.note or ""}],
    }
    _upsert(DISCOVERED_FILE, app)
    _set_job_status(job["id"], "discovered")
    print(f"DISCOVERED {app['id']}  {app['company']} - {app['role']}")
    return 0


def cmd_prepare(args):
    app = _load_app(args.job_id)
    payload = _read_input(args.file) if args.file else {}
    for key in ("answers", "cv", "account", "uncertainties", "missing_information", "notes"):
        if key in payload:
            app[key] = payload[key]
    # answers must be well-formed
    for a in app.get("answers", []):
        if not isinstance(a, dict) or "question" not in a or "answer" not in a:
            raise TrackError("each answer must be {question, answer[, evidence, limit, uncertain]}")
    # CV must actually exist if claimed
    if app.get("cv"):
        cvp = (ROOT / app["cv"]) if not Path(app["cv"]).is_absolute() else Path(app["cv"])
        if not cvp.exists():
            raise TrackError(f"cv '{app['cv']}' does not exist - do not claim an upload that did not happen")
    if app["status"] == "discovered":
        _transition(app, "prepared", args.note or "form filled, not submitted")
    else:
        app.setdefault("history", []).append({"at": now_iso(), "status": app["status"], "note": args.note or "updated"})
        _upsert(FILE_FOR[app["status"]], app)
    print(f"PREPARED {app['id']}  answers={len(app.get('answers', []))}  cv={app.get('cv')}")
    return 0


def render_gate(app: dict) -> str:
    job = find_job(app["job_id"]) or {}
    lines = [
        "=" * 72,
        "HUMAN SUBMISSION GATE - nothing has been submitted",
        "=" * 72,
        f"Company:      {app.get('company')}",
        f"Role:         {app.get('role')}",
        f"Location:     {app.get('location') or job.get('location')}",
        f"URL:          {app.get('url')}",
        f"Match score:  {app.get('score') if app.get('score') is not None else job.get('score')}",
        "",
        f"CV being used: {app.get('cv') or 'NONE (profile/cv.pdf missing or not uploaded)'}",
        f"Account:       {app.get('account') or 'n/a'}",
        "",
        "Application questions and generated answers:",
    ]
    if not app.get("answers"):
        lines.append("  (none recorded)")
    for i, a in enumerate(app.get("answers", []), 1):
        tag = "  [UNCERTAIN]" if a.get("uncertain") else ""
        lim = f" (limit: {a['limit']})" if a.get("limit") else ""
        lines.append(f"  {i}. Q: {a['question']}{lim}{tag}")
        for ln in str(a["answer"]).splitlines() or [""]:
            lines.append(f"     A: {ln}")
        if a.get("evidence"):
            lines.append(f"     evidence: {a['evidence']}")
    lines += ["", "Uncertainties:"]
    lines += [f"  - {u}" for u in app.get("uncertainties", [])] or ["  (none)"]
    lines += ["", "Missing information (needs the candidate):"]
    lines += [f"  - {m}" for m in app.get("missing_information", [])] or ["  (none)"]
    lines += [
        "",
        "-" * 72,
        "Waiting for explicit approval for THIS application, e.g. 'Submit it'.",
        "'Find good jobs and apply' is NOT approval.",
        "-" * 72,
    ]
    return "\n".join(lines)


def cmd_await(args):
    app = _load_app(args.job_id)
    if app["status"] == "prepared":
        _transition(app, "awaiting_approval", "gate shown to the candidate")
    elif app["status"] != "awaiting_approval":
        raise TrackError(f"cannot await approval from status {app['status']}")
    print(render_gate(app))
    return 0


def cmd_gate(args):
    print(render_gate(_load_app(args.job_id)))
    return 0


def validate_approval_text(text: str) -> None:
    t = (text or "").strip()
    if not t:
        raise TrackError("--approval-text is required: The candidate's literal words approving THIS application")
    if len(t.split()) > 12:
        raise TrackError("approval text is too long to be a specific approval - quote only the candidate's approval phrase")
    if not _APPROVAL_OK.search(t):
        raise TrackError(f"'{t}' does not look like an explicit submission approval (expected e.g. 'Submit it')")
    if _APPROVAL_GENERIC.search(t):
        raise TrackError(f"'{t}' is a general instruction, not approval for a specific application")


def cmd_submit(args):
    app = _load_app(args.job_id)
    if app["status"] != "awaiting_approval":
        raise TrackError(f"status is {app['status']}; the gate must be shown first (`track.py await {args.job_id}`)")
    if not (args.confirmation or "").strip():
        raise TrackError("--confirmation is required: the text the site displayed confirming submission. "
                         "Do not record a submission the website did not confirm.")
    if args.standing_approval:
        # Standing approval is valid ONLY for a flag-free record. This is the guardrail:
        # the agent may not clear a flag itself to qualify an application.
        if not _STANDING_APPROVAL_GRANTED:
            raise TrackError("no standing approval is on file: config.json has "
                             "standing_approval.granted = false. Show the gate and get a "
                             "per-application approval phrase instead.")
        if not _STANDING_APPROVAL_TEXT.strip() or not _STANDING_APPROVAL_DATE.strip():
            raise TrackError("config.json grants standing approval but records no text/date for it; "
                             "fill in the candidate's literal words and the date they said them.")
        if args.acknowledge_missing:
            raise TrackError("--standing-approval cannot be combined with --acknowledge-missing: "
                             "a record with missing_information is not flag-free")
        if app.get("uncertainties"):
            raise TrackError("standing approval does not cover this application: it has "
                             f"{len(app['uncertainties'])} uncertainty flag(s). Show the gate and get "
                             "a per-application approval phrase from the candidate instead.")
        if app.get("missing_information"):
            raise TrackError("standing approval does not cover this application: it has "
                             f"{len(app['missing_information'])} missing_information item(s).")
        app["approval"] = {"approved": True, "approved_at": now_iso(), "mode": "standing",
                           "approval_text": _STANDING_APPROVAL_TEXT,
                           "standing_approval_granted": _STANDING_APPROVAL_DATE,
                           "note": (args.approval_text or "").strip() or None}
        transition_note = "submitted under standing approval (record was flag-free)"
    else:
        validate_approval_text(args.approval_text)
        if app.get("missing_information") and not args.acknowledge_missing:
            raise TrackError("application still has missing_information; resolve it or pass --acknowledge-missing "
                             "if the candidate approved submitting without it")
        app["approval"] = {"approved": True, "approved_at": now_iso(), "mode": "per-application",
                           "approval_text": args.approval_text.strip()}
        transition_note = "submitted after explicit approval"
    app["submitted_at"] = now_iso()
    app["confirmation"] = args.confirmation.strip()
    app["reference_number"] = args.reference
    _transition(app, "submitted", transition_note)
    print(f"SUBMITTED {app['id']}  {app['company']} - {app['role']}  ref={args.reference or '-'}"
          + ("  [standing approval]" if args.standing_approval else ""))
    return 0


def cmd_reject(args):
    _, app = find_application(args.job_id)
    if app:
        if app["status"] in ("submitted",):
            raise TrackError("cannot reject a submitted application; add a note instead")
        app["rejection_reason"] = args.reason
        _transition(app, "rejected", args.reason)
        print(f"REJECTED {app['id']}  ({args.reason})")
    else:
        job = find_job(args.job_id)
        if not job:
            raise TrackError(f"no job or application {args.job_id}")
        _set_job_status(job["id"], "rejected", f"rejected: {args.reason}")
        print(f"REJECTED job {job['id']}  ({args.reason})")
    return 0


def cmd_show(args):
    path, app = find_application(args.job_id)
    job = find_job(args.job_id if args.job_id.startswith("job_") else "job_" + args.job_id.split("_", 1)[1])
    if getattr(args, "brief", False) and job:
        # compact: the fields the agent needs to start an application, then the description as text
        keys = ("id", "company", "role", "url", "source", "location", "remote", "deadline", "status", "score", "flags", "notes")
        for k in keys:
            if job.get(k) not in (None, "", [], {}):
                print(f"{k}: {job[k]}")
        if app:
            print(f"application: {app.get('status')} ({path.name})")
        print("---")
        print(job.get("description", ""))
        return 0
    out = {"job": job, "application": app, "application_file": path.name if path else None}
    print(json.dumps(out, indent=2))
    return 0


def cmd_status(_args):
    jobs = load_json(JOBS_FILE)
    by = {}
    for j in jobs:
        by[j.get("status", "?")] = by.get(j.get("status", "?"), 0) + 1
    print(f"jobs/jobs.json: {len(jobs)} job(s)  " + ", ".join(f"{k}={v}" for k, v in sorted(by.items())))
    cv = "present" if CV_PATH.exists() else "MISSING"
    print(f"profile/cv.pdf: {cv}")
    for label, path in (("discovered", DISCOVERED_FILE), ("prepared/awaiting", PREPARED_FILE),
                        ("submitted", APPLIED_FILE), ("rejected", REJECTED_FILE)):
        recs = load_json(path)
        print(f"{label:18s} {len(recs):3d}")
        for r in sorted(recs, key=lambda r: -(r.get("score") or 0)):
            print(f"    {r['id']}  {r.get('score','-'):>3}  {r['company']} - {r['role']}  [{r['status']}]")
    accounts = load_json(ACCOUNTS_FILE)
    print(f"accounts: {len(accounts)}")
    return 0


def cmd_validate(_args):
    problems = 0

    def bad(msg):
        nonlocal problems
        problems += 1
        print("PROBLEM:", msg)

    for msg in config_problems():
        bad(msg)

    for path in ALL_DATA_FILES + [ACCOUNTS_FILE]:
        try:
            data = load_json(path)
        except json.JSONDecodeError as e:
            bad(f"{path.name}: invalid JSON ({e})")
            continue
        if not isinstance(data, list):
            bad(f"{path.name}: top level must be a list")
    # schema-light checks (no external deps)
    for j in load_json(JOBS_FILE):
        for k in ("id", "company", "role", "url", "source", "location", "status", "first_seen"):
            if k not in j:
                bad(f"job {j.get('id')} missing '{k}'")
        if j.get("id") and j["id"] != job_id(j.get("url"), j.get("company"), j.get("role")):
            bad(f"job {j['id']} id does not match its url/company/role hash")
    ids = {}
    for status_file, expected in ((DISCOVERED_FILE, {"discovered"}), (PREPARED_FILE, {"prepared", "awaiting_approval"}),
                                  (APPLIED_FILE, {"submitted"}), (REJECTED_FILE, {"rejected"})):
        for a in load_json(status_file):
            ids.setdefault(a.get("id"), []).append(status_file.name)
            if a.get("status") not in expected:
                bad(f"{a.get('id')} in {status_file.name} has status {a.get('status')}")
            if status_file == APPLIED_FILE:
                if not (a.get("approval") or {}).get("approved"):
                    bad(f"{a['id']} submitted without recorded approval")
                if not a.get("confirmation"):
                    bad(f"{a['id']} submitted without site confirmation text")
            if not find_job(a.get("job_id", "")):
                bad(f"{a.get('id')} references unknown job {a.get('job_id')}")
    for aid, files in ids.items():
        if len(files) > 1:
            bad(f"{aid} present in multiple state files: {files}")
    # secrets must never be in tracked JSON: check KEYS (any depth) and non-description string values
    secret_keys = re.compile(r"^(password|passwd|pwd|cookie|cookies|li_at|jsessionid|access_token|refresh_token|"
                             r"token|secret|client_secret|otp|auth_code|session|session_id|api_key)$", re.I)
    free_text = {"description", "notes", "answer", "question", "evidence", "confirmation", "requirements"}

    def walk(obj, path, fname):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if secret_keys.match(str(k)):
                    bad(f"{fname}: key '{'.'.join(path + [str(k)])}' looks like a credential - must not be stored in JSON")
                walk(v, path + [str(k)], fname)
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                walk(v, path + [str(i)], fname)
        elif isinstance(obj, str) and not (path and path[-1] in free_text):
            for m in _EMAIL.finditer(obj):
                if m.group(0).lower() != CANONICAL_EMAIL:
                    bad(f"{fname}: field '{'.'.join(path)}' contains a non-canonical email address {m.group(0)}")

    for path in ALL_DATA_FILES + [ACCOUNTS_FILE]:
        try:
            walk(load_json(path), [], path.name)
        except json.JSONDecodeError:
            pass  # reported above
    # CV must exist and must carry the canonical email, not the Claude-account one
    if not CV_PATH.exists():
        print("WARNING: profile/cv.pdf missing - applications will run as dry runs (cv: null)")
    else:
        import shutil, subprocess
        if shutil.which("pdftotext"):
            txt = subprocess.run(["pdftotext", str(CV_PATH), "-"], capture_output=True, text=True).stdout
            found = {m.group(0).lower() for m in _EMAIL.finditer(txt)}
            for e in sorted(found - {CANONICAL_EMAIL}):
                bad(f"profile/cv.pdf shows a non-canonical email ({e}) - regenerate the CV with {CANONICAL_EMAIL}")
            if CANONICAL_EMAIL not in found:
                bad(f"profile/cv.pdf does not contain the canonical email {CANONICAL_EMAIL}")
    print(f"validate: {problems} problem(s)")
    return 1 if problems else 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("add-job"); s.add_argument("--file"); s.set_defaults(fn=cmd_add_job)
    s = sub.add_parser("discover"); s.add_argument("job_id"); s.add_argument("--note"); s.add_argument("--force", action="store_true"); s.set_defaults(fn=cmd_discover)
    s = sub.add_parser("prepare"); s.add_argument("job_id"); s.add_argument("--file"); s.add_argument("--note"); s.set_defaults(fn=cmd_prepare)
    s = sub.add_parser("await"); s.add_argument("job_id"); s.set_defaults(fn=cmd_await)
    s = sub.add_parser("gate"); s.add_argument("job_id"); s.set_defaults(fn=cmd_gate)
    s = sub.add_parser("submit"); s.add_argument("job_id")
    s.add_argument("--approval-text", required=False, default="",
                   help="the candidate's literal approval words for THIS application (required unless --standing-approval)")
    s.add_argument("--standing-approval", action="store_true",
                   help="record the submission under the candidate's standing approval from config.json; "
                        "refused unless standing_approval.granted is true AND the record has "
                        "NO uncertainties and NO missing_information")
    s.add_argument("--confirmation", required=True, help="confirmation text shown by the site after submission")
    s.add_argument("--reference"); s.add_argument("--acknowledge-missing", action="store_true")
    s.set_defaults(fn=cmd_submit)
    s = sub.add_parser("reject"); s.add_argument("job_id"); s.add_argument("--reason", required=True); s.set_defaults(fn=cmd_reject)
    s = sub.add_parser("show"); s.add_argument("job_id"); s.add_argument("--brief", action="store_true", help="key fields + plain description"); s.set_defaults(fn=cmd_show)
    s = sub.add_parser("status"); s.set_defaults(fn=cmd_status)
    s = sub.add_parser("validate"); s.set_defaults(fn=cmd_validate)

    args = p.parse_args(argv)
    try:
        return args.fn(args)
    except TrackError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
