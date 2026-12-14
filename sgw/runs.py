"""Run log: what each run added compared with the previous run.

State of the last run (which minutes, projects and actions were known) is kept in
data/state.json; each run appends a record to data/runs.json and data/out/runs.csv
feeds the sheet's Runs tab. Kept local (not committed): records can name projects
in detail and the repo is public.
"""
import csv
import datetime as dt
import json

from .config import DATA, OUT

STATE = DATA / "state.json"
RUNS = DATA / "runs.json"
SG = ("in", "border", "check")
LABEL = {"in": "in", "border": "border", "check": "check"}
RUN_COLS = ["run_date", "window", "new_minutes", "new_projects", "updated_projects",
            "new_spring_glen", "cost_usd", "minutes_added", "spring_glen_detail", "summary"]


def action_key(a):
    where = a["app_number"] or "; ".join(a["addresses"]) or a["description"][:60]
    return f"{a['town']}|{a['board']}|{a['meeting_date']}|{where}"


def _fmt(d):
    return dt.date.fromisoformat(d).strftime("%-m/%-d") if d else ""


def record(meetings, projects, actions, cost, since, until, note=""):
    """Diff this build against the saved state, append a run record, save new state."""
    prev = json.loads(STATE.read_text()) if STATE.exists() else None
    minutes_now = {f"{m['key']}-{f['file_id']}": m for m in meetings for f in m["minutes"]}
    akeys = {action_key(a): a for a in actions}
    pids = {p["project_id"] for p in projects}

    if prev is None:
        new_min, new_actions, new_pids = list(minutes_now), [], set()
    else:
        new_min = [k for k in minutes_now if k not in set(prev["minutes"])]
        new_actions = [a for k, a in akeys.items() if k not in set(prev["actions"])]
        new_pids = pids - set(prev["projects"])
    updated = {a["project_id"] for a in new_actions} - new_pids

    sg_lines = []
    for a in sorted(new_actions, key=lambda a: a["meeting_date"]):
        if a["sg"] in SG:
            where = "; ".join(a["addresses"]) or a["description"][:60]
            tag = "new" if a["project_id"] in new_pids else "update"
            sg_lines.append(f"{where} ({a['town']}, {LABEL[a['sg']]}, {tag}): {a['board']} {_fmt(a['meeting_date'])}"
                            f" {a['action'].replace('_', ' ')}"
                            + (f"; next: {a['next_step']}" if a["next_step"] else ""))
    min_lines = sorted(f"{minutes_now[k]['town']} {minutes_now[k]['board']} {_fmt(minutes_now[k]['date'])}"
                       for k in new_min)

    if prev is None:
        summary = (f"Baseline load: {len(minutes_now)} sets of minutes, {len(projects)} projects, "
                   f"{sum(p['spring_glen'] in SG for p in projects)} in or near Spring Glen. {note}").strip()
    elif not new_min:
        summary = "No new minutes posted since the last run."
    else:
        summary = (f"{len(new_min)} new set(s) of minutes; {len(new_pids)} new project(s), "
                   f"{len(updated)} updated; "
                   + (f"{len(sg_lines)} Spring Glen item(s)." if sg_lines else "nothing new in Spring Glen."))

    rec = {
        "run_date": dt.date.today().isoformat(), "window": f"{since} to {until}",
        "new_minutes": len(new_min), "new_projects": len(new_pids), "updated_projects": len(updated),
        "new_spring_glen": len(sg_lines), "cost_usd": round(cost, 3),
        "minutes_added": "; ".join(min_lines) if prev is not None else f"{len(min_lines)} (baseline)",
        "spring_glen_detail": "\n".join(sg_lines), "summary": summary,
    }
    runs = json.loads(RUNS.read_text()) if RUNS.exists() else []
    runs.append(rec)
    RUNS.write_text(json.dumps(runs, indent=1))
    STATE.write_text(json.dumps({"minutes": sorted(minutes_now), "actions": sorted(akeys),
                                 "projects": sorted(pids)}, indent=0))
    write_csv(runs)
    return rec


def write_csv(runs=None):
    runs = runs if runs is not None else (json.loads(RUNS.read_text()) if RUNS.exists() else [])
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "runs.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=RUN_COLS)
        w.writeheader()
        w.writerows(sorted(runs, key=lambda r: r["run_date"], reverse=True))
