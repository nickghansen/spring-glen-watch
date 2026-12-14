"""spring-glen-watch: python -m sgw run --since YYYY-MM-DD [--until YYYY-MM-DD] [--limit N]"""
import argparse
import datetime as dt
import json
import sys

from . import civicclerk, extract
from .build import build, write
from .config import DATA, MODEL, TOWNS


def collect(since, until):
    meetings = []
    for town, cfg in TOWNS.items():
        for m in civicclerk.list_meetings(cfg["tenant"], cfg["boards"], since, until):
            m.update(town=town, tenant=cfg["tenant"], board=cfg["boards"][m["category_id"]])
            meetings.append(m)
    return meetings


def main(argv=None):
    ap = argparse.ArgumentParser(prog="sgw")
    ap.add_argument("cmd", choices=["run", "fetch", "build"],
                    help="fetch: download minutes only (free); build: rebuild outputs from cached "
                         "extractions (no API calls); run: fetch + extract + build")
    ap.add_argument("--since", default=(dt.date.today() - dt.timedelta(days=60)).isoformat())
    ap.add_argument("--until", default=(dt.date.today() + dt.timedelta(days=1)).isoformat())
    ap.add_argument("--limit", type=int, help="extract at most N new minutes documents")
    ap.add_argument("--force", action="store_true", help="re-extract even if cached")
    a = ap.parse_args(argv)

    meetings = collect(a.since, a.until)
    (DATA / "meetings.json").write_text(json.dumps(meetings, indent=1))
    docs = [(m, f) for m in meetings for f in m["minutes"]]
    print(f"{len(meetings)} meetings, {len(docs)} minutes documents")

    client = extract.client() if a.cmd == "run" else None
    extractions, new, spent, usage_in, usage_out = {}, 0, 0.0, 0, 0
    for m, f in docs:
        key = f"{m['tenant']}-{f['file_id']}"
        text = civicclerk.minutes_text(m["tenant"], f["file_id"])
        cached = (extract.EXTRACTED / f"{key}.json").exists()
        if a.cmd == "fetch":
            continue
        if not cached and (a.cmd == "build" or (a.limit is not None and new >= a.limit)):
            continue
        e = extract.extract(client, key, m["board"], m["date"], text, force=a.force)
        if not cached or a.force:
            new += 1
            u = e["_meta"]["usage"]
            spent += e["_meta"]["cost_usd"]; usage_in += u["input_tokens"]; usage_out += u["output_tokens"]
            print(f"  {m['date']} {m['board']:<24} items={len(e['items']):>2} "
                  f"in={u['input_tokens']:>6} out={u['output_tokens']:>6} ${e['_meta']['cost_usd']:.4f}")
        extractions[(m["town"], f["file_id"])] = e

    if a.cmd == "fetch":
        return
    if new:
        print(f"extracted {new} new docs with {MODEL}: in={usage_in} out={usage_out} tokens, ${spent:.3f}")
    projects, actions, rows = build(meetings, extractions)
    write(projects, actions, rows)
    from collections import Counter
    print("projects by spring_glen:", dict(Counter(p["spring_glen"] for p in projects)))
    print("wrote data/out/*.csv and docs/data.json")


if __name__ == "__main__":
    sys.exit(main())
