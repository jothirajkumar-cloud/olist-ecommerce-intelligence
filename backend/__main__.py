"""Run the self-contained site and a small, local, read-only preview of its inputs."""

import uvicorn
from fastapi import FastAPI
from fastapi.responses import FileResponse

from . import ROOT
from .snapshot import snapshot

app = FastAPI(
    title="Olist public snapshot", docs_url=None, redoc_url=None, openapi_url=None
)


@app.get("/")
def home():
    return FileResponse(ROOT / "index.html")


app.get("/api/snapshot")(snapshot)

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000, proxy_headers=False)
