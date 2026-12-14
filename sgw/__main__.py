"""spring-glen-watch: python -m sgw run --since YYYY-MM-DD [--until YYYY-MM-DD] [--limit N]"""
import argparse
import datetime as dt
import json
import sys

from . import civicclerk, extract, revize
from .build import build, write
from . import runs
from .config import DATA, MODEL, TOWNS

HISTORY_START = "2025-12-01"


def collect(since, until, towns=None):
    meetings = []
    for town, cfg in TOWNS.items():
        if towns and town not in towns:
            continue
        if cfg["source"] == "civicclerk":
            found = civicclerk.list_meetings(cfg["tenant"], cfg["boards"], since, until)
            for m in found:
                m["board"] = cfg["boards"][m["category_id"]]
        else:
            found = []
            for path, board in cfg["boards"].items():
                for m in revize.list_meetings(cfg["base"], path, since, until):
                    m["board"] = board
                    found.append(m)
        for m in found:
            m.update(town=town, key=cfg["key"], code=cfg["code"], source=cfg["source"],
                     tenant=cfg.get("tenant"))
        meetings += found
    meetings.sort(key=lambda m: (m["date"], m["town"], m["board"]))
    return meetings


def text_of(m, f):
    if m["source"] == "civicclerk":
        return civicclerk.minutes_text(m["tenant"], f["file_id"])
    return revize.minutes_text(m["key"], f)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="sgw")
    ap.add_argument("cmd", choices=["run", "fetch", "build"],
                    help="fetch: download minutes only (free); build: rebuild outputs from cached "
                         "extractions (no API calls); run: fetch + extract + build")
    ap.add_argument("--since", default=HISTORY_START,
                    help="start of the tracked history; outputs cover everything since (default %(default)s)")
    ap.add_argument("--until", default=(dt.date.today() + dt.timedelta(days=1)).isoformat())
    ap.add_argument("--limit", type=int, help="extract at most N new minutes documents")
    ap.add_argument("--force", action="store_true", help="re-extract even if cached")
    ap.add_argument("--town", action="append", help="limit to a town (repeatable); default all")
    a = ap.parse_args(argv)

    meetings = collect(a.since, a.until, a.town)
    (DATA / "meetings.json").write_text(json.dumps(meetings, indent=1))
    docs = [(m, f) for m in meetings for f in m["minutes"]]
    print(f"{len(meetings)} meetings, {len(docs)} minutes documents")

    client = extract.client() if a.cmd == "run" else None
    extractions, new, spent, usage_in, usage_out = {}, 0, 0.0, 0, 0
    for m, f in docs:
        key = f"{m['key']}-{f['file_id']}"
        text = text_of(m, f)
        cached = (extract.EXTRACTED / f"{key}.json").exists()
        if a.cmd == "fetch":
            continue
        if not cached and (a.cmd == "build" or (a.limit is not None and new >= a.limit)):
            continue
        if len(text.strip()) < 200:
            print(f"  {m['date']} {m['town']} {m['board']}: no text layer in minutes PDF, skipped ({f['url']})")
            continue
        e = extract.extract(client, key, f"{m['town']} {m['board']}", m["date"], text, force=a.force)
        if not cached or a.force:
            new += 1
            u = e["_meta"]["usage"]
            spent += e["_meta"]["cost_usd"]; usage_in += u["input_tokens"]; usage_out += u["output_tokens"]
            print(f"  {m['date']} {m['code']} {m['board']:<24} items={len(e['items']):>2} "
                  f"in={u['input_tokens']:>6} out={u['output_tokens']:>6} ${e['_meta']['cost_usd']:.4f}")
        extractions[(m["town"], f["file_id"])] = e

    if a.cmd == "fetch":
        return
    if new:
        print(f"extracted {new} new docs with {MODEL}: in={usage_in} out={usage_out} tokens, ${spent:.3f}")
    projects, actions, rows = build(meetings, extractions)
    write(projects, actions, rows)
    if a.cmd == "run" and not a.town:
        rec = runs.record(meetings, projects, actions, spent, a.since, a.until)
        print("run log:", rec["summary"])
        if rec["spring_glen_detail"]:
            print("  " + rec["spring_glen_detail"].replace("\n", "\n  "))
    from collections import Counter
    print("projects by spring_glen:", dict(Counter(p["spring_glen"] for p in projects)))
    print("wrote data/out/*.csv and docs/data.json")


if __name__ == "__main__":
    sys.exit(main())
