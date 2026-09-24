#!/usr/bin/env python3
"""Compact page snapshot for playwright-cli sessions.

`playwright-cli snapshot` returns the whole accessibility tree (8-40 KB on an
ATS page). This wrapper runs it and prints only what an agent filling a form
needs: interactive elements with their refs, headings, alerts, labels and
question text. Container wrappers, nav/banner/footer, URLs, placeholders and
cursor hints are dropped. Typically 5-10x smaller.

Usage
  python3 scripts/snap.py -s greenhouse                 # filtered snapshot of the session page
  python3 scripts/snap.py -s greenhouse --target e123   # partial snapshot under a ref
  python3 scripts/snap.py -s greenhouse --grep "option" # only lines matching a regex (after filtering)
  python3 scripts/snap.py -s greenhouse --all           # keep banner/nav/footer too
  python3 scripts/snap.py --file .playwright-cli/page-*.yml   # filter an existing snapshot file
  python3 scripts/snap.py -s greenhouse --raw           # unfiltered passthrough
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys

# Roles always kept (with ref) - what the agent clicks/fills/reads.
KEEP_ROLES = {
    "textbox", "combobox", "searchbox", "spinbutton", "button", "radio",
    "checkbox", "option", "listbox", "menuitem", "tab", "switch", "slider",
    "heading", "alert", "status", "dialog", "link", "img",
}
# Roles whose *text content* matters (labels, questions) but which have no
# interactive value themselves. Kept only if they carry text.
TEXT_ROLES = {"generic", "paragraph", "text", "cell", "rowheader", "columnheader",
              "listitem", "strong", "term", "definition", "group", "label", "legend"}
# Subtrees dropped unless --all.
DROP_SUBTREES = {"banner", "navigation", "contentinfo", "complementary"}
# Lines dropped always.
DROP_LINE = re.compile(r"^\s*- (/url|/placeholder|/src):")
NOISE_TEXT = {"Skip to main content", "* Indicates a required field"}

LINE = re.compile(r"^(?P<indent>\s*)- (?P<role>'?[a-z]+'?)(?P<rest>.*)$")


def compact(lines: list[str], keep_all: bool, maxlen: int) -> list[str]:
    out: list[str] = []
    drop_until_indent: int | None = None
    for raw in lines:
        if not raw.strip() or DROP_LINE.match(raw):
            continue
        m = LINE.match(raw)
        if not m:
            continue
        indent = len(m.group("indent"))
        if drop_until_indent is not None:
            if indent > drop_until_indent:
                continue
            drop_until_indent = None
        role = m.group("role").strip("'")
        rest = m.group("rest")
        if role in DROP_SUBTREES and not keep_all:
            drop_until_indent = indent
            continue
        if role == "listbox" and '"items selected"' in rest:
            drop_until_indent = indent  # the "N item selected, X" line already says this
            continue
        # strip noise attributes
        rest = re.sub(r"\s*\[cursor=[^\]]*\]", "", rest)
        rest = re.sub(r"\s*\[aria-hidden\]", "", rest)
        rest = rest.rstrip(":")
        has_ref = "[ref=" in rest
        # text after the role: either "name" [attrs] or ": content"
        content = rest
        if role in KEEP_ROLES:
            if role == "img" and not re.search(r'"[^"]+"', rest):
                continue  # unnamed image
            if role == "link" and not keep_all and re.search(r'"(Skip to main content|Candidate Privacy Notice|Learn more\.)', rest):
                continue
        elif role in TEXT_ROLES:
            # keep only if it carries visible text (quoted name or ": text")
            txt = re.sub(r"\s*\[ref=[^\]]*\]", "", rest).strip(" :")
            txt = re.sub(r"\[[a-z-]+(=[^\]]*)?\]", "", txt).strip()
            if not txt or txt.strip('"') in NOISE_TEXT:
                continue
            if txt.startswith("current value is") or txt in {"MM", "DD", "YYYY"}:
                continue
            if re.fullmatch(r"©.*", txt):
                continue
            if txt.startswith(("current step", "completed step", "step ")):
                continue
            if txt in {"Expanded", "0 items selected"}:
                continue
            # labels don't need refs; keep only the text
            content = txt
        else:
            # main, list, table, rowgroup, row, form, region, search, etc. -> structural; skip
            continue
        # tidy the role label
        if role == "generic":
            role_label = "-"
        else:
            role_label = role
        body = content.strip()
        body = re.sub(r"\s*\[level=\d+\]", "", body)
        body = body.replace(" Required\"", "\"").replace(", press delete to clear value.", "")
        if maxlen and len(body) > maxlen:
            # shorten the quoted name first so refs/values at the end survive
            qm = re.match(r'^"([^"]*)"(.*)$', body)
            if qm and len(qm.group(1)) > 40:
                keep = max(40, maxlen - len(qm.group(2)) - 3)
                body = f'"{qm.group(1)[:keep]}…"{qm.group(2)}'
            if len(body) > maxlen:
                body = body[: maxlen - 1] + "…"
        out.append(re.sub(r" {2,}", " ", f"{' ' * (indent // 4)}{role_label} {body}").rstrip())
    return _dedupe_labels(out)


def _dedupe_labels(lines: list[str]) -> list[str]:
    """Drop a '- Label*' line when the next line is an interactive element named 'Label…'."""
    res: list[str] = []
    skip = False
    for i, ln in enumerate(lines):
        if skip:
            skip = False
            continue
        st = ln.strip()
        if st.startswith("- ") and i + 1 < len(lines):
            label = st[2:].strip().strip('"').rstrip("*").strip()
            nxt = lines[i + 1]
            m = re.search(r'^\s*(\w+) "([^"]*)"(.*)$', nxt)
            if m and label and m.group(2).lower().startswith(label.lower()):
                continue
            if m and m.group(1) == "spinbutton" and re.fullmatch(r"\d{4}", label):
                continue  # date-widget echo of the spinbutton value
            # react-select style: the chosen value sits in a text node right before the combobox
            if (m and m.group(1) == "combobox" and ": " not in m.group(3)
                    and len(label) <= 120 and not label.endswith(("?", "*", ":"))):
                res.append(nxt.rstrip() + f" = {label}")
                skip = True
                continue
        res.append(ln)
    return res


def run_snapshot(session: str | None, target: str | None) -> str:
    cmd = ["playwright-cli"]
    if session:
        cmd.append(f"-s={session}")
    cmd.append("snapshot")
    if target:
        cmd.append(target)
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        sys.stderr.write(p.stderr or p.stdout)
        sys.exit(p.returncode)
    return p.stdout


def extract_yaml(text: str) -> tuple[str, list[str]]:
    """Split playwright-cli output into (header lines like Page URL, yaml lines)."""
    header = []
    for ln in text.splitlines():
        if ln.startswith("- Page URL:") or ln.startswith("- Page Title:"):
            header.append(ln[2:])
    m = re.search(r"```yaml\n(.*?)\n```", text, re.S)
    yaml = m.group(1).splitlines() if m else text.splitlines()
    return "\n".join(header), yaml


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-s", "--session", help="playwright-cli session name")
    ap.add_argument("--target", help="ref or selector for a partial snapshot")
    ap.add_argument("--file", help="filter an existing snapshot .yml instead of taking one")
    ap.add_argument("--grep", help="regex; print only filtered lines that match (case-insensitive)")
    ap.add_argument("--all", action="store_true", help="keep banner/nav/footer subtrees")
    ap.add_argument("--raw", action="store_true", help="print the unfiltered snapshot")
    ap.add_argument("--maxlen", type=int, default=200, help="truncate each line to N chars (0 = no limit)")
    args = ap.parse_args()

    if args.file:
        text = open(args.file, encoding="utf-8").read()
    else:
        text = run_snapshot(args.session, args.target)
    header, yaml = extract_yaml(text)
    if args.raw:
        print(text)
        return
    lines = compact(yaml, args.all, args.maxlen)
    if args.grep:
        rx = re.compile(args.grep, re.I)
        lines = [l for l in lines if rx.search(l)]
    if header:
        print(header)
    print("\n".join(lines))
    sys.stderr.write(f"[snap] {len(yaml)} -> {len(lines)} lines\n")


if __name__ == "__main__":
    main()
