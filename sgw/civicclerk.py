"""CivicClerk public API: list meetings and fetch minutes as plain text."""
import io
import json
import re
import time
import urllib.parse
import urllib.request

from pypdf import PdfReader

from .config import RAW


def api(tenant):
    return f"https://{tenant}.api.civicclerk.com/v1"


def file_url(tenant, file_id, plain=False):
    return f"{api(tenant)}/Meetings/GetMeetingFileStream(fileId={file_id},plainText={'true' if plain else 'false'})"


def _get(url, timeout=60, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "spring-glen-watch/0.1"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(2 * (i + 1))


def list_meetings(tenant, category_ids, since, until):
    """Meetings for the given boards with since <= date < until (YYYY-MM-DD)."""
    cats = ",".join(str(c) for c in category_ids)
    flt = f"categoryId in ({cats}) and startDateTime ge {since} and startDateTime lt {until}"
    url = f"{api(tenant)}/Events?" + urllib.parse.urlencode(
        {"$filter": flt, "$orderby": "startDateTime asc", "$top": 500})
    meetings = []
    while url:
        page = json.loads(_get(url))
        for e in page["value"]:
            minutes = [f for f in e.get("publishedFiles") or [] if f["type"] == "Minutes"]
            agenda = [f for f in e.get("publishedFiles") or [] if f["type"] == "Agenda"]
            meetings.append({
                "event_id": e["id"],
                "date": e["startDateTime"][:10],
                "category_id": e["categoryId"],
                "name": e["eventName"],
                "canceled": bool(re.search(r"cancel", e["eventName"], re.I)),
                "minutes": [{"file_id": f["fileId"], "posted": f["publishOn"][:10], "name": f["name"],
                             "url": file_url(tenant, f["fileId"])} for f in minutes],
                "agenda_file_id": agenda[0]["fileId"] if agenda else None,
            })
        url = page.get("@odata.nextLink")
    return meetings


def minutes_text(tenant, file_id):
    """Plain text of a minutes file, cached on disk.

    CivicClerk's plainText conversion sometimes returns nothing for a PDF that
    does have a text layer; then read the PDF itself with pypdf.
    """
    path = RAW / f"{tenant}-{file_id}.txt"
    if not path.exists() or len(path.read_text(encoding="utf-8", errors="replace").strip()) < 200:
        path.parent.mkdir(parents=True, exist_ok=True)
        text = _get(file_url(tenant, file_id, plain=True)).decode("utf-8", "replace")
        if len(text.strip()) < 200:
            reader = PdfReader(io.BytesIO(_get(file_url(tenant, file_id))))
            text = "\n".join((pg.extract_text() or "") for pg in reader.pages)
        path.write_text(text, encoding="utf-8")
    return path.read_text(encoding="utf-8", errors="replace")
