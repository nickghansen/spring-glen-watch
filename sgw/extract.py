"""Use Claude to pull structured land-use items out of meeting minutes."""
import json
import re

import anthropic

from .config import EFFORT, EXTRACTED, MODEL, PRICES

ACTIONS = ["received", "hearing_opened", "continued", "tabled", "approved",
           "approved_with_conditions", "denied", "denied_without_prejudice",
           "withdrawn", "referred", "discussed", "other"]

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["meeting_summary", "items"],
    "properties": {
        "meeting_summary": {"type": "string"},
        "items": {"type": "array", "items": {
            "type": "object",
            "additionalProperties": False,
            "required": ["app_number", "app_type", "addresses", "applicant", "description",
                         "action", "action_detail", "next_step", "next_date",
                         "related_refs", "town_wide"],
            "properties": {
                "app_number": {"type": "string"},
                "app_type": {"type": "string"},
                "addresses": {"type": "array", "items": {"type": "string"}},
                "applicant": {"type": "string"},
                "description": {"type": "string"},
                "action": {"type": "string", "enum": ACTIONS},
                "action_detail": {"type": "string"},
                "next_step": {"type": "string"},
                "next_date": {"type": "string"},
                "related_refs": {"type": "array", "items": {"type": "string"}},
                "town_wide": {"type": "boolean"},
            },
        }},
    },
}

SYSTEM = """You extract land-use agenda items from municipal board meeting minutes \
(planning & zoning, zoning board of appeals, inland wetlands, economic development) \
for a neighborhood tracker.

Return every item that concerns a specific property, project, or application, plus \
town-wide regulation changes (zone text amendments, plan of conservation and development). \
Skip procedural business: roll call, approval of prior minutes, public comment with no \
specific project, staff reports with no project, adjournment.

Field rules:
- app_number: the application/permit number exactly as written (e.g. "26-1403"); "" if none.
- app_type: e.g. "Variance", "Special Permit and Site Plan", "Wetlands Permit", \
"Zone Change", "Zone Text Amendment", "Discussion".
- addresses: every street address the item concerns, as written with street number \
(e.g. "1795 Paradise Avenue"). Include "0 <street>" lot references. [] if none.
- description: 1-2 plain sentences on what is proposed (use, size, units, relief sought).
- action: what this board did with the item at THIS meeting.
- action_detail: one short sentence: the vote/outcome and any conditions or reasons.
- next_step: what happens next, if stated or clearly implied (e.g. "Hearing continued \
to 12/9", "Awaiting Inland Wetlands de minimis determination"). "" if none.
- next_date: YYYY-MM-DD of the next scheduled hearing/meeting for this item if stated; else "".
- related_refs: mentions of this project before OTHER boards or other application \
numbers (e.g. "Inland Wetlands de minimis request", "ZBA variance #26-6702"). [] if none.
- town_wide: true for regulation changes not tied to one property.
- meeting_summary: one sentence on what land-use items this meeting handled.

Name private individuals (homeowners, residents, members of the public) only in the \
applicant field; elsewhere say "the applicant", "the owner" or "a resident". Businesses, \
organizations and town bodies may be named anywhere.

Do not guess at facts not in the minutes; leave a field "" rather than invent it."""


def clean(text):
    """Collapse the heavy whitespace in CivicClerk plain text to save tokens."""
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def cost(model, usage):
    pin, pout = PRICES.get(model, (0, 0))
    return (usage["input_tokens"] * pin + usage["output_tokens"] * pout) / 1e6


def extract(client, key, board, date, text, force=False):
    """Extract items from one minutes document; cached by key."""
    path = EXTRACTED / f"{key}.json"
    if path.exists() and not force:
        return json.loads(path.read_text())
    resp = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=SYSTEM,
        output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content":
                   f"Board: {board}\nMeeting date: {date}\n\n<minutes>\n{clean(text)}\n</minutes>"}],
    )
    if resp.stop_reason in ("refusal", "max_tokens"):
        raise RuntimeError(f"{key}: stop_reason={resp.stop_reason}")
    data = json.loads(next(b.text for b in resp.content if b.type == "text"))
    usage = {"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens}
    data["_meta"] = {"model": resp.model, "usage": usage, "cost_usd": round(cost(resp.model, usage), 4)}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1))
    return data


def client():
    return anthropic.Anthropic()
