"""Bundle data/out/*.csv into one formatted workbook for upload to Google Sheets.

Tabs: Projects, Actions, Meetings, About. Writes data/out/spring-glen-watch.xlsx.
"""
import csv
import datetime as dt
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "out"
RANK = {"in": 0, "border": 1, "check": 2, "out": 3, "unlocated": 4, "town-wide": 5}

HEAD_FILL = PatternFill("solid", fgColor="1D2330")
HEAD_FONT = Font(bold=True, color="FFFFFF")
SG_FILL = {"in": "DBEAFE", "border": "EEF2FF", "check": "FEF3C7"}
LINK_FONT = Font(color="2563EB", underline="single")

# (header label, csv field, width, kind)
TABS = {
    "Projects": ("projects.csv", [
        ("Project ID", "project_id", 24, "text"), ("Spring Glen", "spring_glen", 11, "text"),
        ("Town", "town", 11, "text"), ("Address", "addresses", 30, "text"), ("Description", "description", 60, "wrap"),
        ("Applicant", "applicant", 22, "text"), ("Boards", "boards", 26, "text"),
        ("Current board", "current_board", 20, "text"), ("Status", "status", 18, "text"),
        ("Next step", "next_step", 45, "wrap"), ("Next date", "next_date", 11, "date"),
        ("First seen", "first_seen", 11, "date"), ("Last seen", "last_seen", 11, "date"),
        ("App #", "app_numbers", 14, "text"),
        ("Lat", "lat", 10, "num"), ("Lon", "lon", 11, "num")]),
    "Actions": ("actions.csv", [
        ("Meeting date", "meeting_date", 11, "date"), ("Town", "town", 11, "text"),
        ("Board", "board", 20, "text"), ("Project ID", "project_id", 24, "text"), ("Spring Glen", "spring_glen", 11, "text"),
        ("App #", "app_number", 10, "text"), ("Type", "app_type", 22, "text"),
        ("Address", "addresses", 30, "text"), ("Action", "action", 18, "text"),
        ("Detail", "action_detail", 55, "wrap"), ("Next step", "next_step", 40, "wrap"),
        ("Next date", "next_date", 11, "date"), ("Related", "related_refs", 30, "wrap"),
        ("Minutes", "minutes_link", 9, "link")]),
    "Meetings": ("meetings.csv", [
        ("Meeting date", "meeting_date", 11, "date"), ("Town", "town", 11, "text"),
        ("Board", "board", 20, "text"), ("Meeting", "meeting", 30, "wrap"),
        ("Minutes posted", "minutes_posted", 9, "text"), ("Posted on", "minutes_posted_on", 11, "date"),
        ("Items", "items", 7, "num"), ("Spring Glen items", "spring_glen_items", 9, "num"),
        ("Summary", "summary", 80, "wrap"), ("Minutes", "minutes_link", 9, "link"),
        ("Extraction cost ($)", "cost_usd", 10, "money")]),
    "Runs": ("runs.csv", [
        ("Run date", "run_date", 11, "date"), ("Summary", "summary", 50, "wrap"),
        ("New Spring Glen items", "spring_glen_detail", 70, "wrap"),
        ("New minutes", "new_minutes", 9, "num"), ("New projects", "new_projects", 9, "num"),
        ("Updated projects", "updated_projects", 9, "num"), ("Spring Glen items", "new_spring_glen", 9, "num"),
        ("Minutes added", "minutes_added", 50, "wrap"), ("Cost ($)", "cost_usd", 9, "money"),
        ("Window", "window", 24, "text")]),
}

ABOUT = [
    ("Spring Glen land-use watch", ""),
    ("Generated", dt.date.today().isoformat()),
    ("Source", "Minutes of Planning & Zoning, Zoning Board of Appeals, Inland Wetlands and Economic Development: "
               "Hamden via its CivicClerk portal; North Haven via northhaven-ct.gov board pages (posted once approved)."),
    ("Extraction", "Items pulled from each set of minutes by Claude; check the minutes link before relying on a row."),
    ("Spring Glen: in", "Geocoded inside the boundary (Hartford Tpke, Skiff St, Lake Whitney / Mill River, "
                        "Waite St incl. Doren Ave), more than 20 m from the edge."),
    ("Spring Glen: border", "Within 300 m of the boundary; addresses on the boundary streets usually land here."),
    ("Spring Glen: check", "No mappable address, but the street or text points to Spring Glen."),
    ("Spring Glen: out / unlocated / town-wide", "Outside; no address and no Spring Glen mention; "
                                                 "or a town-wide regulation change."),
    ("Projects", "One row per project. Board appearances are linked when they share an address or "
                 "application number, including numbers cited in another board's minutes."),
    ("Actions", "One row per item per meeting."),
    ("Meetings", "Every scheduled meeting in range, whether minutes are posted yet, and what was found."),
    ("Runs", "One row per run, newest first: minutes that appeared since the previous run, new and updated "
             "projects, and the Spring Glen items among them."),
]


def value(raw, kind):
    if raw in ("", None):
        return None
    if kind == "date":
        first = raw.split(",")[0].strip()
        try:
            return dt.date.fromisoformat(first)
        except ValueError:
            return raw
    if kind in ("num", "money"):
        try:
            return float(raw) if "." in raw else int(raw)
        except ValueError:
            return raw
    return raw


def main(dest=OUT / "spring-glen-watch.xlsx"):
    wb = Workbook()
    wb.remove(wb.active)
    for tab, (fname, cols) in TABS.items():
        rows = list(csv.DictReader(open(OUT / fname, newline="")))
        if tab == "Projects":
            rows.sort(key=lambda r: (RANK.get(r["spring_glen"], 9), "".join(chr(255 - ord(c)) for c in r["last_seen"])))
        ws = wb.create_sheet(tab)
        for c, (label, _, width, _) in enumerate(cols, 1):
            cell = ws.cell(1, c, label)
            cell.fill, cell.font = HEAD_FILL, HEAD_FONT
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            ws.column_dimensions[get_column_letter(c)].width = width
        ws.cell(1, 1).comment = Comment(
            f"Source: Hamden (CivicClerk) and North Haven (northhaven-ct.gov) minutes, extracted by spring-glen-watch, {dt.date.today().isoformat()}", "sgw")
        sg_col = next((i for i, c in enumerate(cols, 1) if c[1] == "spring_glen"), None)
        for r, row in enumerate(rows, 2):
            for c, (_, field, _, kind) in enumerate(cols, 1):
                raw = row.get(field, "")
                if kind == "link":
                    url = raw.split(" ")[0] if raw else ""
                    cell = ws.cell(r, c, "minutes" if url else None)
                    if url:
                        cell.hyperlink, cell.font = url, LINK_FONT
                    continue
                cell = ws.cell(r, c, value(raw, kind))
                if kind == "date" and isinstance(cell.value, dt.date):
                    cell.number_format = "yyyy-mm-dd"
                elif kind == "money":
                    cell.number_format = "0.000"
                cell.alignment = Alignment(vertical="top", wrap_text=(kind == "wrap"))
            if sg_col and row.get("spring_glen") in SG_FILL:
                ws.cell(r, sg_col).fill = PatternFill("solid", fgColor=SG_FILL[row["spring_glen"]])
        ws.freeze_panes = "B2" if tab == "Projects" else "A2"
        ws.auto_filter.ref = ws.dimensions
    ws = wb.create_sheet("About")
    for r, (k, v) in enumerate(ABOUT, 1):
        ws.cell(r, 1, k).font = Font(bold=True, size=13 if r == 1 else 11)
        ws.cell(r, 2, v).alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 36, 100
    wb.save(dest)
    print(dest, dest.stat().st_size, "bytes")


if __name__ == "__main__":
    main(*(Path(a) for a in sys.argv[1:]))
