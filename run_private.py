"""Serve the built React UI and the protected backend in the same local process."""

import argparse
import getpass
import os
import sys
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from backend import DB, HISTORY
from backend.snapshot import snapshot
from portal.access import HOST, ORIGIN, PORT, PrivatePortal
from portal.owner import local_owner

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "frontend" / "dist"


def sample_app():
    data = snapshot()

    async def overview(request):
        return JSONResponse(data)

    return Starlette(routes=[Route("/api/v1/overview", overview)])


def load_backend(folder: Path):
    folder = folder.resolve()
    if not (folder / "src" / "api" / "main.py").is_file():
        raise SystemExit(
            "Cannot find the advanced backend in "
            + str(folder)
            + ". Use --sample to open the atlas."
        )
    os.chdir(folder)
    sys.path.insert(0, str(folder))
    from src.api.main import app

    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--backend", type=Path, help="Optional path to a trusted legacy backend."
    )
    mode.add_argument("--sample", action="store_true", help="Use the saved atlas only.")
    mode.add_argument(
        "--enable-groq",
        action="store_true",
        help="Opt in to external requests. Usage can incur charges.",
    )
    args = parser.parse_args()
    if not (DIST / "index.html").is_file() or not (DIST / "assets").is_dir():
        raise SystemExit("Build the private UI first. See docs/LOCAL.md.")
    if args.sample:
        print("Atlas only. Using public state aggregates.")
        backend = sample_app()
    elif args.backend:
        backend = load_backend(args.backend)
    else:
        from backend.api import create_app

        if not DB.is_file():
            raise SystemExit(
                "Import the Olist CSVs with python -m backend.ingest or pass --sample."
            )
        key = None
        if args.enable_groq:
            key = (
                os.getenv("GROQ_API_KEY")
                or getpass.getpass("Groq API key for this session (hidden) > ").strip()
            )
        backend = create_app(DB, HISTORY, key)
    app = PrivatePortal(backend, DIST, local_owner(), sample=args.sample)
    print(
        "After Uvicorn starts, open", ORIGIN, "in your browser. Press Ctrl+C to stop."
    )
    uvicorn.run(
        app,
        host=HOST,
        port=PORT,
        workers=1,
        proxy_headers=False,
        access_log=False,
        server_header=False,
    )


if __name__ == "__main__":
    main()
