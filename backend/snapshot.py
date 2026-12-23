"""Read the exact aggregate artifacts bundled into the public React build."""

import json

from . import SHOWCASE
from .ingest import REGIONS


def snapshot():
    data = json.loads((SHOWCASE / "states.json").read_text(encoding="utf8"))
    total = sum(s["revenueCents"] for s in data)
    return {
        "state_sales": [
            {
                "state": s["code"],
                "macro_region": REGIONS[s["code"]],
                "orders": s["orders"],
                "revenue_brl": s["revenueCents"] / 100,
                "unique_customers": s["customers"],
                "revenue_share_pct": 100 * s["revenueCents"] / total,
            }
            for s in data
        ],
        "orders": sum(s["orders"] for s in data),
        "bookings_brl": total / 100,
        "top_three_share_pct": 100
        * sum(sorted((s["revenueCents"] for s in data), reverse=True)[:3])
        / total,
        "evidence": json.loads((SHOWCASE / "evidence.json").read_text(encoding="utf8")),
    }
