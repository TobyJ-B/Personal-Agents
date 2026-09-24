#!/usr/bin/env python3
"""Silent, token-cheap form helpers on top of playwright-cli.

Each subcommand does the click/snapshot/find/click dance internally and prints
one line per action (or nothing on success with -q), so the agent does not
have to read a snapshot between steps.

  pw.py -s SESSION select REF "Option label" [--filter TEXT]
      Open the dropdown at REF (combobox or its toggle button), optionally type
      TEXT to filter, then click the option whose name starts with the label.
      Works for react-select (Greenhouse), Workday search-combos and native
      selects. Verifies the option was clicked; exit 1 if not found.

  pw.py -s SESSION selects REF="Option" REF2="Option 2|filter" REF3="Option 3|filter!" ...
      Many selects in one go (filter after '|', optional). A trailing '!' on the filter presses
      Enter after typing it - required by Workday search-combos (university, field of study,
      "how did you hear"); NEVER use it on Greenhouse, where Enter submits the form.

  pw.py -s SESSION fill REF="text" REF2="text" ...
      Fill several text fields.

  pw.py -s SESSION chars REF "D2Vflsva"
      Type one character into each of N consecutive textboxes starting at REF
      (security-code widgets that use one box per character).

  pw.py -s SESSION options REF
      Print the option labels of a dropdown (opens it, lists, closes it).

  pw.py -s SESSION values [--grep RE]
      Print every textbox/combobox/checkbox/radio with its current value, plus
      any [invalid] flag or "required" error text - the cheap way to verify a
      page before moving on.

  pw.py -s SESSION click REF | press KEY | upload REF /abs/file.pdf
      Thin passthroughs, silent on success.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from snap import compact, extract_yaml  # noqa: E402

SESSION: str | None = None
QUIET = False


def cli(*args: str, check: bool = True) -> str:
    cmd = ["playwright-cli"] + ([f"-s={SESSION}"] if SESSION else []) + list(args)
    p = subprocess.run(cmd, capture_output=True, text=True)
    if check and p.returncode != 0:
        msg = (p.stderr or p.stdout).strip().splitlines()
        err = next((l for l in msg if l.startswith("Error")), msg[-1] if msg else "playwright-cli failed")
        sys.exit(f"pw: {' '.join(args[:2])}: {err}")
    return p.stdout


def snapshot_lines() -> list[str]:
    _, yaml = extract_yaml(cli("snapshot"))
    return compact(yaml, keep_all=True, maxlen=0)  # portals (dropdown lists) can live under nav/banner


def find_ref(lines: list[str], pattern: str) -> str | None:
    rx = re.compile(pattern, re.I)
    for ln in lines:
        if rx.search(ln):
            m = re.search(r"\[ref=([a-z0-9]+)\]", ln)
            if m:
                return m.group(1)
    return None


def _log(msg: str) -> None:
    if not QUIET:
        print(msg)


def _option_pattern(label: str) -> str:
    return r'^\s*option "' + re.escape(label)


def do_select(ref: str, label: str, filt: str | None) -> bool:
    cli("press", "Escape", check=False)  # close any open list that would block the click
    cli("click", ref)
    if filt:
        enter = filt.endswith("!")          # "filter!" = press Enter to run the search (Workday
        filt = filt.rstrip("!")             # search-combos). Never use on Greenhouse: Enter submits.
        cli("fill", ref, filt, check=False)
        if enter:
            cli("press", "Enter", check=False)
    # poll: async option lists (school search etc.) can take a few seconds
    opt, lines = None, []
    for i in range(10):
        time.sleep(0.7)
        lines = snapshot_lines()
        opt = find_ref(lines, _option_pattern(label))
        if opt or (not filt and any(l.strip().startswith("option ") for l in lines)):
            break
        if i == 2 and not any(l.strip().startswith("option ") for l in lines):
            cli("click", ref)  # the first click may have toggled an already-open list closed
    if opt is None:
        # tolerate dash variants ("4 - Advanced" vs "4 – Advanced") and a leading-number match
        loose = re.escape(label).replace(r"\ \-\ ", r"\s*[-–—]\s*")
        opt = find_ref(lines, r'^\s*option "' + loose)
    if opt is None and not filt and " " in label:
        num = label.split()[0]
        if num.rstrip(".").isdigit():
            opt = find_ref(lines, r'^\s*option "' + re.escape(num) + r"\b")
    if opt is None and not filt:
        # some combos only populate after typing (Workday search-combos). Type the label as a
        # filter - never press Enter: inside a form Enter submits and corrupts Greenhouse state.
        cli("fill", ref, label, check=False)
        for _ in range(8):
            time.sleep(0.7)
            lines = snapshot_lines()
            opt = find_ref(lines, _option_pattern(label))
            if opt:
                break
    if opt is None:
        cli("press", "Escape", check=False)
        avail = [re.sub(r"\s*\[ref=[^\]]*\]", "", l.strip()) for l in lines if l.strip().startswith("option ")]
        print(f"pw: select {ref}: no option starting with {label!r}. Options: {avail[:25]}", file=sys.stderr)
        return False
    cli("click", opt)
    time.sleep(0.4)
    _log(f"select {ref} = {label}")
    return True


def do_values(grep: str | None) -> None:
    lines = snapshot_lines()
    keep = re.compile(r"^\s*(textbox|combobox|searchbox|spinbutton|checkbox|radio|button \"(Submit|Save|Next|Continue|Apply)|alert|paragraph (This field is required|Please)|group \"A verification)", re.I)
    rx = re.compile(grep, re.I) if grep else None
    for ln in lines:
        st = ln.strip()
        if "invalid" in st or keep.search(st):
            if rx is None or rx.search(st):
                print(re.sub(r'"([^"]{50})[^"]*"', r'"\1…"', st))


def parse_kv(items: list[str]) -> list[tuple[str, str]]:
    out = []
    for it in items:
        if "=" not in it:
            sys.exit(f"pw: expected REF=value, got {it!r}")
        k, v = it.split("=", 1)
        out.append((k.strip(), v))
    return out


def main() -> None:
    global SESSION, QUIET
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-s", "--session")
    ap.add_argument("-q", "--quiet", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("select"); p.add_argument("ref"); p.add_argument("label"); p.add_argument("--filter")
    p = sub.add_parser("selects"); p.add_argument("items", nargs="+")
    p = sub.add_parser("fill"); p.add_argument("items", nargs="+")
    p = sub.add_parser("chars"); p.add_argument("ref"); p.add_argument("text")
    p = sub.add_parser("options"); p.add_argument("ref")
    p = sub.add_parser("values"); p.add_argument("--grep")
    p = sub.add_parser("click"); p.add_argument("ref")
    p = sub.add_parser("press"); p.add_argument("key")
    p = sub.add_parser("upload"); p.add_argument("ref"); p.add_argument("file")
    a = ap.parse_args()
    SESSION, QUIET = a.session, a.quiet

    if a.cmd == "select":
        sys.exit(0 if do_select(a.ref, a.label, a.filter) else 1)
    elif a.cmd == "selects":
        ok = True
        for ref, val in parse_kv(a.items):
            label, _, filt = val.partition("|")
            ok &= do_select(ref, label, filt or None)
        sys.exit(0 if ok else 1)
    elif a.cmd == "fill":
        for ref, val in parse_kv(a.items):
            cli("fill", ref, val)
            _log(f"fill {ref} = {val}")
    elif a.cmd == "chars":
        m = re.fullmatch(r"([a-z0-9]*?e)(\d+)", a.ref)
        if not m:
            sys.exit("pw: chars needs a ref like e2809")
        prefix, n = m.group(1), int(m.group(2))
        for i, ch in enumerate(a.text):
            cli("fill", f"{prefix}{n + i}", ch)
        _log(f"chars {a.ref}.. = {a.text}")
    elif a.cmd == "options":
        cli("click", a.ref)
        time.sleep(0.8)
        for ln in snapshot_lines():
            if ln.strip().startswith("option "):
                print(re.sub(r"\s*\[ref=[^\]]*\]", "", ln.strip()[7:]))
        cli("press", "Escape", check=False)
    elif a.cmd == "values":
        do_values(a.grep)
    elif a.cmd == "click":
        cli("click", a.ref); _log(f"click {a.ref}")
    elif a.cmd == "press":
        cli("press", a.key); _log(f"press {a.key}")
    elif a.cmd == "upload":
        cli("click", a.ref, check=False)
        cli("upload", str(Path(a.file).resolve()))
        _log(f"upload {a.file}")


if __name__ == "__main__":
    main()
