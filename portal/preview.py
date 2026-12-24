"""Preview the published page and its saved inputs on loopback."""

import json
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse

ROOT = Path(__file__).resolve().parent.parent
SHOWCASE = ROOT / "frontend" / "showcase"
app = FastAPI(title="Olist public snapshot", docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/")
def home():
    return FileResponse(ROOT / "index.html")


@app.get("/api/snapshot")
def snapshot():
    from src.analytics.queries import STATE_TO_MACRO_REGION

    states = json.loads((SHOWCASE / "states.json").read_text(encoding="utf8"))
    total = sum(s["revenueCents"] for s in states)
    return {
        "state_sales": [
            {
                "state": s["code"],
                "macro_region": STATE_TO_MACRO_REGION[s["code"]],
                "orders": s["orders"],
                "revenue_brl": s["revenueCents"] / 100,
                "unique_customers": s["customers"],
                "revenue_share_pct": 100 * s["revenueCents"] / total,
            }
            for s in states
        ],
        "orders": sum(s["orders"] for s in states),
        "bookings_brl": total / 100,
        "top_three_share_pct": 100
        * sum(sorted((s["revenueCents"] for s in states), reverse=True)[:3]) / total,
        "evidence": json.loads((SHOWCASE / "evidence.json").read_text(encoding="utf8")),
    }


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, proxy_headers=False)
