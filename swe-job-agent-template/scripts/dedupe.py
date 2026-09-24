#!/usr/bin/env python3
"""Duplicate detection across jobs/ and applications/.

Usage
-----
  # Is this job already known? (exit 0 = new, exit 1 = duplicate)
  python3 scripts/dedupe.py check --url URL [--company C] [--role R] [--json]

  # Check a batch of candidate jobs (JSON list on stdin or --file), print the new ones
  python3 scripts/dedupe.py filter --file candidates.json

  # Scan all data files for duplicates already present
  python3 scripts/dedupe.py scan

Match signals, in order of confidence:
  1. identical normalised URL
  2. identical normalised company + normalised role
  3. same LinkedIn numeric job id embedded in *any* url-like field
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict

from common import (
    ALL_DATA_FILES, ROOT, iter_all_records, job_id, load_json,
    normalize_company, normalize_role, normalize_url,
)

_LI_ID = re.compile(r"linkedin\.com/jobs/view/(\d+)")


def _url_fields(rec: dict):
    for key in ("url", "listing_url", "apply_url", "application_url"):
        v = rec.get(key)
        if v:
            yield v


class Index:
    """In-memory index of everything already recorded."""

    def __init__(self):
        self.by_url: dict[str, list] = defaultdict(list)
        self.by_company_role: dict[str, list] = defaultdict(list)
        self.by_linkedin_id: dict[str, list] = defaultdict(list)
        for path, rec in iter_all_records():
            self.add(rec, path.relative_to(ROOT).as_posix())

    def add(self, rec: dict, origin: str = "<batch>") -> None:
        """Index one record (used for already-stored records and for in-batch dedupe)."""
        where = (origin, rec.get("id"))
        for u in _url_fields(rec):
            nu = normalize_url(u)
            if nu:
                self.by_url[nu].append(where)
            m = _LI_ID.search(nu)
            if m:
                self.by_linkedin_id[m.group(1)].append(where)
        ck = f"{normalize_company(rec.get('company'))}|{normalize_role(rec.get('role'))}"
        if ck != "|":
            self.by_company_role[ck].append(where)

    def matches(self, url=None, company=None, role=None) -> list[dict]:
        hits = []
        nu = normalize_url(url)
        if nu and nu in self.by_url:
            hits.append({"signal": "url", "key": nu, "records": self.by_url[nu]})
        m = _LI_ID.search(nu) if nu else None
        if m and m.group(1) in self.by_linkedin_id:
            recs = self.by_linkedin_id[m.group(1)]
            if not any(h["records"] == recs for h in hits):
                hits.append({"signal": "linkedin_id", "key": m.group(1), "records": recs})
        if company and role:
            ck = f"{normalize_company(company)}|{normalize_role(role)}"
            if ck in self.by_company_role:
                hits.append({"signal": "company+role", "key": ck, "records": self.by_company_role[ck]})
        return hits


def cmd_check(args):
    idx = Index()
    hits = idx.matches(args.url, args.company, args.role)
    result = {
        "duplicate": bool(hits),
        "candidate_id": job_id(args.url, args.company, args.role),
        "normalized_url": normalize_url(args.url),
        "matches": hits,
    }
    if args.json:
        print(json.dumps(result, indent=2))
    elif hits:
        print(f"DUPLICATE ({result['candidate_id']}):")
        for h in hits:
            for f, rid in h["records"]:
                print(f"  via {h['signal']:13s} -> {rid} in {f}")
    else:
        print(f"NEW ({result['candidate_id']})")
    return 1 if hits else 0


def cmd_filter(args):
    raw = open(args.file, encoding="utf-8").read() if args.file else sys.stdin.read()
    candidates = json.loads(raw)
    if not isinstance(candidates, list):
        candidates = [candidates]
    idx = Index()
    new, dupes = [], []
    for c in candidates:
        cid = job_id(c.get("url"), c.get("company"), c.get("role"))
        hits = idx.matches(c.get("url"), c.get("company"), c.get("role"))
        if hits:
            dupes.append({"id": cid, "company": c.get("company"), "role": c.get("role"),
                          "reason": [h["signal"] for h in hits],
                          "matches": [rid for h in hits for _, rid in h["records"]]})
        else:
            c["id"] = cid
            new.append(c)
            idx.add(c)  # so a repeat later in the same batch is caught
    print(json.dumps({"new": new, "duplicates": dupes}, indent=2))
    return 0


def cmd_scan(_args):
    problems = 0
    idx = Index()
    for label, table in (("url", idx.by_url), ("company+role", idx.by_company_role),
                         ("linkedin_id", idx.by_linkedin_id)):
        for key, recs in table.items():
            distinct = {rid for _, rid in recs}
            # The same record legitimately appears in jobs.json AND one applications file
            # (job_x / app_x). Flag only when >1 distinct *job* hashes share a key.
            hashes = {rid.split("_", 1)[1] for rid in distinct if rid}
            if len(hashes) > 1:
                problems += 1
                print(f"DUPLICATE by {label}: {key}")
                for f, rid in recs:
                    print(f"    {rid} in {f}")
    # Also: an application id must not appear in more than one state file
    seen = defaultdict(list)
    for path in ALL_DATA_FILES[1:]:
        for rec in load_json(path):
            seen[rec.get("id")].append(path.name)
    for rid, files in seen.items():
        if len(files) > 1:
            problems += 1
            print(f"APPLICATION IN MULTIPLE STATE FILES: {rid} -> {files}")
    total = sum(len(load_json(p)) for p in ALL_DATA_FILES)
    print(f"Scanned {total} records across {len(ALL_DATA_FILES)} files: "
          f"{problems} problem(s).")
    return 1 if problems else 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="check one candidate job")
    c.add_argument("--url")
    c.add_argument("--company")
    c.add_argument("--role")
    c.add_argument("--json", action="store_true")
    c.set_defaults(fn=cmd_check)

    f = sub.add_parser("filter", help="filter a JSON list of candidates, keep the new ones")
    f.add_argument("--file", help="JSON file (default: stdin)")
    f.set_defaults(fn=cmd_filter)

    s = sub.add_parser("scan", help="find duplicates already present in the data files")
    s.set_defaults(fn=cmd_scan)

    args = p.parse_args(argv)
    if args.cmd == "check" and not (args.url or (args.company and args.role)):
        p.error("check needs --url or both --company and --role")
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
