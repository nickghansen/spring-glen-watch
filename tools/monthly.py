"""Monthly run: fetch + extract, build the workbook, check the public map data for
personal names, and (with --push) commit and push the map.

Prints one JSON object at the end (after a line "=== RESULT ===") for the
scheduled task to read: the run record, workbook path and sha256, and whether
the map was pushed. Exit code 0 even when the push is held back; check "pushed".

    .venv/bin/python tools/monthly.py [--push]   # full run
    .venv/bin/python tools/monthly.py --push-only  # re-check names and push; no new run

Applicant names flagged in the public data but reviewed as businesses or
organizations go in data/public-names-ok.txt (one per line) and are not flagged again.
"""
import csv
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OK_FILE = ROOT / "data/public-names-ok.txt"
PY = str(ROOT / ".venv/bin/python")
ORG = re.compile(r"\b(LLC|L\.L\.C|Inc|Corp|Co\b|Company|Town|City|State|Church|University|College|School|"
                 r"Association|Trust|Authority|Department|Dept|Commission|Board|Bank|Properties|Realty|"
                 r"Partners|Group|Associates|Holdings|Development|Developers|Hospital|Club|Society|"
                 r"Foundation|Center|Centre|Ministries|Restaurant|Market|Owners|Hamden|Haven)\b", re.I)


def sh(*args):
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True)
    return r.returncode, (r.stdout + r.stderr)


def name_leaks():
    """Personal-looking applicant names that appear in the public map data."""
    public = (ROOT / "docs/data.json").read_text()
    ok = {l.strip().lower() for l in OK_FILE.read_text().splitlines()} if OK_FILE.exists() else set()
    leaks = set()
    for p in csv.DictReader(open(ROOT / "data/out/projects.csv")):
        for name in re.split(r"\s*(?:;|,| and | & )\s*", p.get("applicant") or ""):
            name = name.strip()
            if len(name) < 4 or name.lower() in ok or ORG.search(name) or " " not in name or re.search(r"\d", name):
                continue
            surname = name.split()[-1]
            if (re.search(rf"\b{re.escape(name)}\b", public, re.I)
                    or re.search(rf"\b(?:Mr|Ms|Mrs|Dr|Attorney|Atty)\.? {re.escape(surname)}\b", public)):
                leaks.add(name)
    return sorted(leaks)


def main():
    push_only = "--push-only" in sys.argv
    push = push_only or "--push" in sys.argv
    if not push_only:
        code, log = sh(PY, "-m", "sgw", "run")
        print(log[-4000:])
        if code:
            print("=== RESULT ===\n" + json.dumps({"ok": False, "stage": "sgw run", "error": log[-1500:]}))
            return 1
        code, xlog = sh(PY, "tools/to_xlsx.py")
        if code:
            print("=== RESULT ===\n" + json.dumps({"ok": False, "stage": "to_xlsx", "error": xlog[-1500:]}))
            return 1
    xlsx = ROOT / "data/out/spring-glen-watch.xlsx"
    runs = json.loads((ROOT / "data/runs.json").read_text())
    leaks = name_leaks()
    pushed, push_note = False, ""
    if push and not leaks:
        sh("git", "add", "docs", "data/geocode-cache.json", "data/meetings.json")
        code, out = sh("git", "diff", "--cached", "--quiet")
        if code == 0:
            push_note = "no map changes"
        else:
            sh("git", "commit", "-q", "-m", f"Monthly update {runs[-1]['run_date']}")
            code, out = sh("git", "push", "-q")
            pushed, push_note = code == 0, out.strip()[-500:]
    elif leaks:
        push_note = "held back: possible personal names in public data"
    print("=== RESULT ===\n" + json.dumps({
        "ok": True, "run": runs[-1], "xlsx": str(xlsx),
        "sha256": hashlib.sha256(xlsx.read_bytes()).hexdigest(),
        "name_leaks": leaks, "pushed": pushed, "push_note": push_note,
    }, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
