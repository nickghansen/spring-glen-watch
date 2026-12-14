"""Revize town sites (North Haven): parse board year pages, fetch minutes PDFs as text.

Each board has a page per year (e.g. .../planning_and_zoning_commission/2026.php)
with a table: one row per meeting, links for Agenda / Minutes / Notice / Video.
North Haven posts minutes only once approved, usually at the next meeting.
"""
import datetime as dt
import hashlib
import io
import re
import time
import urllib.parse
import urllib.request
from html.parser import HTMLParser

from pypdf import PdfReader

from .config import RAW

UA = {"User-Agent": "spring-glen-watch/0.1"}


def _get(url, timeout=60, tries=3):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return r.read()
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


class _Rows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.a = [], None, None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = {"text": "", "links": []}
        elif tag == "a" and self.row is not None:
            self.a = {"href": dict(attrs).get("href") or "", "text": ""}

    def handle_endtag(self, tag):
        if tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row = None
        elif tag == "a" and self.a is not None and self.row is not None:
            self.row["links"].append(self.a)
            self.a = None

    def handle_data(self, data):
        if self.row is not None:
            self.row["text"] += data
        if self.a is not None:
            self.a["text"] += data


def _abs(base, href):
    url = urllib.parse.urljoin(base, href.strip())
    return urllib.parse.quote(url, safe=":/?&=,()%#+")


def _file_id(url):
    """Stable id from the file path (ignores the ?t= cache-buster)."""
    path = urllib.parse.urlsplit(url).path
    return hashlib.sha1(urllib.parse.unquote(path).lower().encode()).hexdigest()[:12]


def _posted(url):
    """Revize appends ?t=YYYYMMDDhhmmss... when a file is uploaded."""
    m = re.search(r"[?&]t=(\d{8})", url)
    return f"{m.group(1)[:4]}-{m.group(1)[4:6]}-{m.group(1)[6:8]}" if m else ""


def list_meetings(base, board_path, since, until):
    """Meetings on one board's year pages with since <= date < until."""
    y0, y1 = int(since[:4]), int(until[:4])
    out = []
    for year in range(y0, y1 + 1):
        page = f"{base}{board_path}/{year}.php"
        try:
            html = _get(page).decode("utf-8", "replace")
        except Exception:
            continue
        p = _Rows()
        p.feed(html)
        for r in p.rows:
            m = re.match(r"\s*(\d{1,2})/(\d{1,2})/(\d{2,4})\s+(.*)", " ".join(r["text"].split()))
            if not m:
                continue
            mo, d, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            date = dt.date(y + 2000 if y < 100 else y, mo, d).isoformat()
            if not (since <= date < until):
                continue
            name = re.split(r"\s+(Agenda|Minutes|Notice|Video|More\.\.\.)\b", m.group(4))[0].strip()
            mins = [_abs(base, a["href"]) for a in r["links"]
                    if a["text"].strip().lower().startswith("minutes") and a["href"]]
            agenda = [_abs(base, a["href"]) for a in r["links"]
                      if a["text"].strip().lower().startswith("agenda") and a["href"]]
            out.append({
                "event_id": f"{board_path}:{date}:{name[:40]}",
                "date": date,
                "name": name,
                "canceled": bool(re.search(r"cancel", name, re.I)),
                "minutes": [{"file_id": _file_id(u), "posted": _posted(u), "url": u} for u in mins],
                "agenda_url": agenda[0] if agenda else None,
            })
    return out


def minutes_text(key_prefix, f):
    """Text of a minutes PDF, cached on disk. '' if the PDF has no text layer."""
    path = RAW / f"{key_prefix}-{f['file_id']}.txt"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        reader = PdfReader(io.BytesIO(_get(f["url"])))
        path.write_text("\n".join((pg.extract_text() or "") for pg in reader.pages), encoding="utf-8")
    return path.read_text(encoding="utf-8")
