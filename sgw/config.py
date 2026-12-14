from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"              # minutes plain text, one file per CivicClerk fileId
EXTRACTED = DATA / "extracted"  # Claude extraction results (JSON), one per fileId
OUT = DATA / "out"              # CSVs for the sheet
DOCS = ROOT / "docs"            # GitHub Pages site (map)

# Boards to watch, per town. "key" prefixes cached files and project ids.
TOWNS = {
    "Hamden": {
        "source": "civicclerk",
        "key": "hamdenct",
        "code": "HAM",
        "tenant": "hamdenct",
        "boards": {
            51: "Planning & Zoning",
            61: "Zoning Board of Appeals",
            47: "Inland Wetlands",
            39: "Economic Development",
        },
    },
    "North Haven": {
        "source": "revize",
        "key": "northhaven",
        "code": "NHV",
        "base": "https://www.northhaven-ct.gov/",
        "boards": {
            "government/commissions/planning_and_zoning_commission": "Planning & Zoning",
            "government/public_meetings/zoning_board_of_appeals": "Zoning Board of Appeals",
            "government/commissions/inland_wetlands_commission": "Inland Wetlands",
            "government/commissions/economic_development_commission": "Economic Development",
        },
    },
}

MODEL = "claude-opus-5-5"
EFFORT = "low"
# $ per million tokens, for the cost log. Thinking tokens bill as output.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}

# Spring Glen classification, in metres from the boundary polygon.
INSIDE_MARGIN_M = 20    # must be this far inside the edge to count as "in"
BORDER_DIST_M = 300     # within this distance (either side) counts as "border"
