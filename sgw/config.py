from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RAW = DATA / "raw"              # minutes plain text, one file per CivicClerk fileId
EXTRACTED = DATA / "extracted"  # Claude extraction results (JSON), one per fileId
OUT = DATA / "out"              # CSVs for the sheet
DOCS = ROOT / "docs"            # GitHub Pages site (map)

# Boards to watch, per town. Only Hamden (CivicClerk) is wired up so far.
TOWNS = {
    "Hamden": {
        "source": "civicclerk",
        "tenant": "hamdenct",
        "boards": {
            51: "Planning & Zoning",
            61: "Zoning Board of Appeals",
            47: "Inland Wetlands",
            39: "Economic Development",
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
