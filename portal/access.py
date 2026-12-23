"""One loopback origin serves both the app and the protected FastAPI endpoints."""

import asyncio
import json
import re
import secrets
import time
from collections import deque
from pathlib import Path

from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send

from .owner import Owner

HOST = "127.0.0.1"
PORT = 8001
ORIGIN = f"http://{HOST}:{PORT}"
COOKIE = "ecommerce_atlas_session"
LIFETIME = 8 * 60 * 60
PAGES = {"/", "/atlas", "/detect", "/ask", "/investigate", "/predict",
         "/simulate", "/optimize", "/verify", "/remember"}
ASSET = re.compile(r"/assets/[A-Za-z0-9._-]+\.(?:js|css|woff2|svg|png|ico)")


def error(message: str, code: int) -> JSONResponse:
    return JSONResponse({"detail": message}, status_code=code)


class PrivatePortal:
    """Run once in one process. Restarting the process revokes all sessions."""

    def __init__(self, backend: ASGIApp, dist: Path, owner: Owner, *, sample=False,
                 clock=time.monotonic):
        self.backend = backend
        self.dist = dist
        self.owner = owner
        self.clock = clock
        self.sample = sample
        self.assets = StaticFiles(directory=dist)
        self.sessions: dict[str, float] = {}
        self.failures: deque[float] = deque()
        self.login_lock = asyncio.Lock()

    def session_info(self, key: str) -> dict:
        now = self.clock()
        self.sessions = {k: end for k, end in self.sessions.items() if end > now}
        if key in self.sessions:
            return {"authenticated": True, "username": self.owner.name,
                    "expiresIn": int(self.sessions[key] - now), "sample": self.sample}
        return {"authenticated": False, "sample": self.sample}

    async def login(self, request: Request) -> Response:
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            return error("Send JSON.", 415)
        body = bytearray()
        async for part in request.stream():
            if len(body) + len(part) > 4096:
                return error("Input too long.", 413)
            body.extend(part)
        try:
            payload = json.loads(body.decode("utf8"))
            name, password = payload["username"], payload["password"]
            if not (isinstance(name, str) and isinstance(password, str)
                    and len(name) <= 40 and 1 <= len(password) <= 256):
                raise ValueError
            password.encode("utf8")
        except (ValueError, KeyError, TypeError, RecursionError):
            return error("Enter a username and password.", 400)
        async with self.login_lock:
            now = self.clock()
            while self.failures and now - self.failures[0] >= 60:
                self.failures.popleft()
            if len(self.failures) >= 5:
                response = error("Too many attempts. Try again in a minute.", 429)
                response.headers["Retry-After"] = "60"
                return response
            if not await asyncio.to_thread(self.owner.matches, name, password):
                self.failures.append(self.clock())
                return error("Check the username and password and try again.", 401)
            self.failures.clear()
            self.sessions.pop(request.cookies.get(COOKIE, ""), None)
            key = secrets.token_urlsafe(32)
            self.sessions[key] = self.clock() + LIFETIME
            while len(self.sessions) > 8:
                self.sessions.pop(next(iter(self.sessions)))
            response = JSONResponse(self.session_info(key))
            # HTTP is only for the local loopback server. Never expose it publicly.
            response.set_cookie(COOKIE, key, httponly=True, samesite="strict", path="/",
                                secure=request.url.scheme == "https")
            return response

    async def session_endpoint(self, request: Request, info: dict) -> Response:
        if request.method == "GET":
            return JSONResponse(info)
        if request.method == "POST":
            return await self.login(request)
        if request.method == "DELETE":
            self.sessions.pop(request.cookies.get(COOKIE, ""), None)
            response = Response(status_code=204)
            response.delete_cookie(COOKIE, path="/", httponly=True, samesite="strict")
            return response
        return error("Unsupported method.", 405)

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] == "lifespan":
            return await self.backend(scope, receive, send)
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http":
            raise RuntimeError("Unexpected ASGI scope")
        request = Request(scope, receive=receive)
        path = scope["path"]
        headers = request.headers

        async def guarded(message):
            if message["type"] == "http.response.start":
                outgoing = MutableHeaders(scope=message)
                for key in set(outgoing):
                    if key.lower().startswith("access-control-"):
                        del outgoing[key]
                outgoing["Cache-Control"] = "no-store"
                outgoing["X-Content-Type-Options"] = "nosniff"
                outgoing["X-Frame-Options"] = "DENY"
                outgoing["Referrer-Policy"] = "same-origin"
                if path in PAGES:
                    outgoing["Content-Security-Policy"] = (
                        "default-src 'self'; object-src 'none'; base-uri 'none'; "
                        "frame-ancestors 'none'; form-action 'self'; "
                        "img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'")
            await send(message)

        write = request.method not in {"GET", "HEAD"}
        origins = headers.getlist("origin")
        if (headers.getlist("host") != [f"{HOST}:{PORT}"]
                or (origins and origins != [ORIGIN])
                or headers.get("sec-fetch-site") not in {None, "same-origin", "none"}
                or (write and (origins != [ORIGIN] or headers.get("x-workspace-request") != "1"))):
            return await error("Open the app at its local address.", 403)(scope, receive, guarded)

        # No data is embedded in the React entry point or the public assets.
        if not write and path in PAGES:
            return await FileResponse(self.dist / "index.html")(scope, receive, guarded)
        if not write and ASSET.fullmatch(path):
            try:
                response = await self.assets.get_response(path.lstrip("/"), scope)
            except HTTPException as exc:
                if exc.status_code != 404:
                    raise
                response = Response(status_code=404)
            return await response(scope, receive, guarded)

        info = self.session_info(request.cookies.get(COOKIE, ""))
        if path == "/api/session":
            response = await self.session_endpoint(request, info)
            return await response(scope, receive, guarded)
        if not info["authenticated"]:
            return await error("Sign in to continue.", 401)(scope, receive, guarded)

        # Default deny above protects every route, including exports and future APIs.
        inner = dict(scope)
        inner["headers"] = [(k, v) for k, v in scope["headers"] if k.lower() != b"cookie"]
        return await self.backend(inner, receive, guarded)
