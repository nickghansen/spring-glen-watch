"""Link extracted items into projects and write the sheet CSVs + map data."""
import csv
import json
import re
from collections import defaultdict

from .config import DOCS, OUT
from .geo import classify, normalize

RANK = {"in": 0, "border": 1, "check": 2, "out": 3, "unlocated": 4, "town-wide": 5}
APPNO = re.compile(r"\b\d{2}-\d{3,5}\b")
# Long streets that only bound Spring Glen: a bare mention says little about location.
EDGE_STREETS = {"whitney ave", "hartford tpke", "skiff st", "waite st", "ridge rd", "dixwell ave"}
SG_STREETS = [s for s in json.loads((DOCS / "sg-streets.json").read_text()) if s not in EDGE_STREETS]


def mentions_sg(item):
    """Address-less item whose text names Spring Glen or one of its interior streets."""
    text = " ".join([item["description"], item["action_detail"], item["next_step"]])
    norm = f" {normalize(text.replace(',', ' '))} "
    return "spring glen" in text.lower() or any(f" {s} " in norm for s in SG_STREETS)


class DSU:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        self.p[self.find(a)] = self.find(b)


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def build(meetings, extractions):
    """meetings: list of dicts (town, board, date, tenant, minutes...).
    extractions: {(town, file_id): extraction dict}. Returns (projects, actions, meeting_rows)."""
    actions, meeting_rows = [], []
    for m in meetings:
        files = m["minutes"]
        ex = [extractions.get((m["town"], f["file_id"])) for f in files]
        ex = [e for e in ex if e]
        items = [i for e in ex for i in e["items"]]
        n_sg = 0
        for f, e in zip(files, ex):
            for it in e["items"]:
                a = dict(it, town=m["town"], code=m["code"], board=m["board"], meeting_date=m["date"],
                         minutes_link=f["url"])
                if it["town_wide"]:
                    a["sg"], a["lat"], a["lon"] = "town-wide", None, None
                elif not it["addresses"]:
                    a["sg"], a["lat"], a["lon"] = ("check" if mentions_sg(it) else "unlocated"), None, None
                else:
                    best = min((classify(ad, m["town"]) for ad in it["addresses"]),
                               key=lambda c: RANK[c[0]])
                    a["sg"], a["lat"], a["lon"] = best
                n_sg += a["sg"] in ("in", "border", "check")
                actions.append(a)
        meeting_rows.append({
            "town": m["town"], "board": m["board"], "meeting_date": m["date"],
            "meeting": m.get("name", ""),
            "minutes_posted": "Y" if files else ("canceled" if m.get("canceled") else
                               "site visit" if re.search(r"site (inspection|walk|visit)", m.get("name", ""), re.I) else "N"),
            "minutes_posted_on": ", ".join(f["posted"] for f in files),
            "minutes_link": " ".join(f["url"] for f in files),
            "items": len(items) if ex else "", "spring_glen_items": n_sg if ex else "",
            "summary": " ".join(e["meeting_summary"] for e in ex),
            "cost_usd": round(sum(e["_meta"]["cost_usd"] for e in ex), 4) if ex else "",
        })

    # Link actions into projects: shared normalized address, shared app number,
    # or an app number cited in related_refs. Same town only.
    dsu = DSU()
    for i, a in enumerate(actions):
        dsu.find(i)
        for ad in a["addresses"]:
            dsu.union(i, f"addr|{a['town']}|{normalize(ad)}")
        nums = ([a["app_number"]] if a["app_number"] else []) + \
            [n for r in a["related_refs"] for n in APPNO.findall(r)]
        for n in nums:
            dsu.union(i, f"app|{a['town']}|{n}")
        if not a["addresses"] and not nums:  # orphan: group by board+description
            dsu.union(i, f"desc|{a['town']}|{a['board']}|{slug(a['description'])[:60]}")

    groups = defaultdict(list)
    for i, a in enumerate(actions):
        groups[dsu.find(i)].append(a)

    projects = []
    for acts in groups.values():
        acts.sort(key=lambda a: a["meeting_date"])
        last = acts[-1]
        addrs = list(dict.fromkeys(ad for a in acts for ad in a["addresses"]))
        nums = list(dict.fromkeys(a["app_number"] for a in acts if a["app_number"]))
        sg = min((a["sg"] for a in acts), key=lambda c: RANK[c])
        pt = next(((a["lat"], a["lon"]) for a in acts if a["lat"] is not None and a["sg"] == sg), (None, None))
        town = last["town"]
        base = normalize(addrs[0]) if addrs else (nums[0] if nums else last["description"][:40])
        pid = f"{last['code']}-{slug(base)}"
        upcoming = [a for a in acts if a["next_date"]]
        projects.append({
            "project_id": pid, "town": town, "spring_glen": sg,
            "addresses": "; ".join(addrs), "description": last["description"],
            "applicant": next((a["applicant"] for a in reversed(acts) if a["applicant"]), ""),
            "boards": " → ".join(dict.fromkeys(a["board"] for a in acts)),
            "current_board": last["board"], "status": last["action"],
            "next_step": last["next_step"],
            "next_date": upcoming[-1]["next_date"] if upcoming and upcoming[-1] is last else last["next_date"],
            "first_seen": acts[0]["meeting_date"], "last_seen": last["meeting_date"],
            "app_numbers": ", ".join(nums), "lat": pt[0], "lon": pt[1],
            "_actions": acts,
        })
        for a in acts:
            a["project_id"] = pid
    # Disambiguate rare id collisions.
    seen = defaultdict(int)
    for p in projects:
        seen[p["project_id"]] += 1
        if seen[p["project_id"]] > 1:
            p["project_id"] += f"-{seen[p['project_id']]}"
            for a in p["_actions"]:
                a["project_id"] = p["project_id"]
    projects.sort(key=lambda p: (RANK[p["spring_glen"]], p["last_seen"]), reverse=False)
    return projects, actions, meeting_rows


PROJECT_COLS = ["project_id", "town", "spring_glen", "addresses", "description", "applicant",
                "boards", "current_board", "status", "next_step", "next_date", "first_seen",
                "last_seen", "app_numbers", "lat", "lon"]
ACTION_COLS = ["project_id", "town", "board", "meeting_date", "app_number", "app_type",
               "addresses", "spring_glen", "action", "action_detail", "next_step", "next_date",
               "related_refs", "minutes_link"]
MEETING_COLS = ["town", "board", "meeting_date", "meeting", "minutes_posted", "minutes_posted_on", "items",
                "spring_glen_items", "summary", "minutes_link", "cost_usd"]


def write(projects, actions, meeting_rows):
    OUT.mkdir(parents=True, exist_ok=True)

    def dump(name, cols, rows):
        with open(OUT / name, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)

    dump("projects.csv", PROJECT_COLS, projects)
    dump("actions.csv", ACTION_COLS, [dict(
        a, addresses="; ".join(a["addresses"]), related_refs="; ".join(a["related_refs"]),
        spring_glen=a["sg"]) for a in sorted(actions, key=lambda a: (a["meeting_date"], a["board"]))])
    dump("meetings.csv", MEETING_COLS, sorted(meeting_rows, key=lambda r: (r["meeting_date"], r["board"]), reverse=True))

    # Public map data: projects in / near Spring Glen. Applicant names and the
    # internal in/border/check flag stay in the (private) sheet only.
    keep = [p for p in projects if p["spring_glen"] in ("in", "border", "check")]
    public_cols = [c for c in PROJECT_COLS if c not in ("applicant", "spring_glen")]
    (DOCS / "data.json").write_text(json.dumps({
        "projects": [dict({k: p[k] for k in public_cols}, timeline=[
            {k: a[k] for k in ("meeting_date", "board", "app_number", "action", "action_detail", "minutes_link")}
            for a in p["_actions"]]) for p in keep],
        "meetings": sorted(meeting_rows, key=lambda r: r["meeting_date"], reverse=True),
    }, indent=1))
