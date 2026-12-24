"""Serve the signed-in local React workspace and the Olist FastAPI application."""

import argparse
import getpass
import os
import sys
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from portal.access import HOST, ORIGIN, PORT, PrivatePortal
from portal.owner import local_owner

ROOT = Path(__file__).resolve().parent
DIST = ROOT / "frontend" / "dist"


def sample_app():
    from portal.preview import snapshot

    data = snapshot()

    async def overview(request):
        return JSONResponse(data)

    return Starlette(routes=[Route("/api/v1/overview", overview)])


def load_backend(folder: Path):
    """Use the bundled src package or a trusted checkout selected on the command line."""
    folder = folder.resolve()
    if not (folder / "src" / "api" / "main.py").is_file():
        raise SystemExit(f"Cannot find src/api/main.py in {folder}. Use --sample for the atlas.")
    os.chdir(folder)
    sys.path.insert(0, str(folder))
    from src.api.main import app

    return app


def configure_groq(enabled: bool):
    # Set these before importing src.config. Its dotenv loader uses override=False,
    # so a local .env cannot silently turn on paid calls in the default mode.
    if not enabled:
        os.environ["GROQ_API_KEY"] = ""
        os.environ["COMMERCEIQ_GROQ_PLANNING"] = "0"
        return
    key = os.getenv("GROQ_API_KEY", "").strip()
    if not key:
        key = getpass.getpass("Groq API key for this session (hidden) > ").strip()
    if not key:
        raise SystemExit("No key supplied. Omit --enable-groq to work offline.")
    os.environ["GROQ_API_KEY"] = key


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--backend", type=Path, help="Optional path to a trusted Olist source checkout.")
    mode.add_argument("--sample", action="store_true", help="Use the saved atlas only.")
    parser.add_argument(
        "--enable-groq", action="store_true",
        help="Opt in to external requests. Usage can incur charges.",
    )
    args = parser.parse_args()
    if not (DIST / "index.html").is_file() or not (DIST / "assets").is_dir():
        raise SystemExit("Build the private UI first. See docs/LOCAL.md.")
    if args.sample:
        if args.enable_groq:
            parser.error("--sample uses only the offline atlas")
        print("Atlas only. Using public state aggregates.")
        backend = sample_app()
    else:
        configure_groq(args.enable_groq)
        backend = load_backend(args.backend or ROOT)
        if not args.backend:
            from src.config import get_settings

            if not get_settings().db_path.is_file():
                raise SystemExit("Import the CSVs with python -m src.etl.build_db or pass --sample.")
    app = PrivatePortal(backend, DIST, local_owner(), sample=args.sample)
    print("After Uvicorn starts, open", ORIGIN, "in your browser. Press Ctrl+C to stop.")
    uvicorn.run(
        app, host=HOST, port=PORT, workers=1, proxy_headers=False,
        access_log=False, server_header=False,
    )


if __name__ == "__main__":
    main()
