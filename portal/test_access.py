"""Offline checks. Use only a temporary owner and an in-process sample API."""
import json
from pathlib import Path
import secrets
import tempfile
import unittest
import httpx
from starlette.applications import Starlette
from starlette.responses import JSONResponse
from starlette.routing import Route

from portal.access import PrivatePortal, COOKIE, LIFETIME, ORIGIN, PAGES
from portal.owner import Owner
from run_private import sample_app, DIST


def fake_api(request):
    return JSONResponse({"ok": True, "received_cookie": bool(request.cookies)},
                        headers={"Access-Control-Allow-Origin": "*"})


class PortalTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.path = Path(cls.temp.name) / "local-owner.json"
        cls.pw = secrets.token_urlsafe(24)
        cls.owner = Owner.create(cls.path, "RegionalAnalyst", cls.pw)
        cls.credentials = {"username": cls.owner.name, "password": cls.pw}
        cls.headers = {"Origin": ORIGIN, "X-Workspace-Request": "1"}

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    async def asyncSetUp(self):
        self.now = 100
        inner = Starlette(routes=[Route("/{path:path}", fake_api, methods=["GET","POST","DELETE"])])
        self.portal = PrivatePortal(inner, DIST, self.owner, clock=lambda:self.now)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.portal),base_url=ORIGIN)
        self.addAsyncCleanup(self.client.aclose)

    async def login(self):
        return await self.client.post("/api/session", headers=self.headers, json=self.credentials)

    async def test_owner_file_is_exclusive_and_contains_no_password(self):
        self.assertNotIn(self.pw, self.path.read_text())
        self.assertEqual(Owner.load(self.path), self.owner)
        with self.assertRaises(FileExistsError):
            Owner.create(self.path, "Other", self.pw)
        with self.assertRaises(ValueError):
            Owner.create(self.path, "Other", "short")

    async def test_all_documented_data_routes_deny_guests(self):
        contract = json.loads((DIST.parent / "openapi.json").read_text(encoding="utf8"))
        for path, operations in contract["paths"].items():
            for method in operations:
                if method not in {"get","post","put","patch","delete"}:
                    continue
                result = await self.client.request(method.upper(),path.replace("{memory_id}","example"),
                                                   headers=self.headers)
                self.assertEqual(result.status_code,401,path)
        for path in ["/docs","/redoc","/openapi.json","/api/other","/portal/owner.py","/.env"]:
            self.assertEqual((await self.client.get(path)).status_code,401)
        self.assertFalse((await self.client.get("/api/session")).json()["authenticated"])

    async def test_public_shell_and_built_assets(self):
        for path in PAGES:
            res=await self.client.get(path)
            self.assertEqual(res.status_code,200)
            self.assertNotIn(self.owner.name, res.text)
            self.assertIn("frame-ancestors 'none'",res.headers["content-security-policy"])
        for path in (DIST / "assets").iterdir():
            res=await self.client.get("/assets/"+path.name)
            self.assertEqual(res.status_code,200)
            self.assertEqual(res.content,path.read_bytes())
        self.assertEqual((await self.client.get("/assets/missing.js")).status_code,404)

    async def test_cookie_and_authenticated_request_lifecycle(self):
        response = await self.login()
        self.assertEqual(response.status_code,200)
        for flag in ["httponly","samesite=strict"]:
            self.assertIn(flag,response.headers["set-cookie"].lower())
        self.assertEqual(response.json()["username"],self.owner.name)
        cookie=self.client.cookies[COOKIE]
        self.assertNotIn(cookie,response.text)
        self.assertTrue((await self.client.get("/api/session")).json()["authenticated"])
        for path in ["/api/v1/overview","/api/v1/analytics/export","/docs","/openapi.json"]:
            result = await self.client.get(path)
            self.assertEqual(result.json(),{"ok":True,"received_cookie":False})
            self.assertEqual(result.headers["cache-control"],"no-store")
            self.assertNotIn("access-control-allow-origin",result.headers)
        res=await self.client.post("/api/v1/intelligence/simulate",headers=self.headers,json={})
        self.assertEqual(res.status_code,200)
        res=await self.client.delete("/api/session",headers=self.headers)
        self.assertEqual(res.status_code,204)
        self.assertNotIn(COOKIE,self.client.cookies)
        self.assertEqual((await self.client.get("/api/v1/overview",headers={"Cookie":COOKIE+"="+cookie})).status_code,401)

    async def test_refresh_login_rotates_cookie_and_expiration_ends_access(self):
        await self.login()
        first=self.client.cookies[COOKIE]
        await self.login()
        self.assertNotIn(first,self.portal.sessions)
        self.assertNotEqual(first,self.client.cookies[COOKIE])
        self.now += LIFETIME + 1
        self.assertEqual((await self.client.get("/api/v1/overview")).status_code,401)
        self.assertFalse((await self.client.get("/api/session")).json()["authenticated"])

    async def test_login_throttle_and_invalid_input(self):
        res=await self.client.post("/api/session",headers=self.headers,json={"extra":"x"*4100})
        self.assertEqual(res.status_code,413)
        res=await self.client.post("/api/session",headers=self.headers,json={"username":42,"password":False})
        self.assertEqual(res.status_code,400)
        for i in range(5):
            data = {"username": self.owner.name, "password": "incorrect"} if i%2==0 else dict(self.credentials,username="Other")
            res=await self.client.post("/api/session",headers=self.headers,json=data)
            self.assertEqual(res.status_code,401)
            self.assertNotIn(COOKIE,self.client.cookies)
        self.assertEqual((await self.login()).status_code,429)
        self.now+=61
        self.assertEqual((await self.login()).status_code,200)

    async def test_only_same_origin_app_writes(self):
        for headers in [{},{"Origin":ORIGIN},{"X-Workspace-Request":"1"},
                        {**self.headers,"Origin":"https://other.example"},
                        {**self.headers,"Sec-Fetch-Site":"cross-site"}]:
            res=await self.client.post("/api/session",json=self.credentials,headers=headers)
            self.assertEqual(res.status_code,403)
        self.assertEqual((await self.client.get("/api/session",headers={"Host":"other.example"})).status_code,403)
        await self.login()
        self.assertEqual((await self.client.delete("/api/session")).status_code,403)
        self.assertEqual((await self.client.get("/api/v1/overview",headers={"Origin":"https://other.example"})).status_code,403)
        self.assertEqual((await self.client.post("/api/v1/analyst/query",json={})).status_code,403)

    async def test_practice_mode_is_explicit_and_never_calls_real_api(self):
        self.portal.backend=sample_app()
        self.portal.sample=True
        self.assertEqual((await self.client.get("/api/v1/overview")).status_code,401)
        self.assertTrue((await self.login()).json()["sample"])
        self.assertEqual(len((await self.client.get("/api/v1/overview")).json()["state_sales"]),27)
        self.assertEqual((await self.client.get("/api/v1/models")).status_code,404)


class BootTests(unittest.TestCase):
    def test_full_launch_loads_fastapi_from_path_with_spaces(self):
        """The real Olist repo can be in a separate Windows worktree."""
        import subprocess
        import sys
        with tempfile.TemporaryDirectory(prefix="Project folder ") as folder:
            api = Path(folder) / 'src' / 'api'
            api.mkdir(parents=True)
            (api.parent / '__init__.py').touch()
            (api / '__init__.py').touch()
            (api / 'main.py').write_text(
                'from fastapi import FastAPI\napp=FastAPI()\n'
                '@app.get("/api/v1/health")\n'
                'async def check(): return {"db_ready":True}\n',
                encoding='utf8')
            probe = """
from pathlib import Path
import sys
import secrets
from fastapi.testclient import TestClient
from run_private import load_backend, DIST, PrivatePortal, ORIGIN
from portal.owner import Owner
folder = Path(sys.argv[1])
pw = secrets.token_urlsafe(24)
owner = Owner.create(folder/'temporary.json', 'Test', pw)
app = PrivatePortal(load_backend(folder), DIST, owner)
with TestClient(app, base_url=ORIGIN) as c:
    assert c.get('/api/v1/health').status_code == 401
    assert c.post('/api/session',json={'username':'Test','password':pw},
                  headers={'Origin':ORIGIN,'X-Workspace-Request':'1'}).status_code == 200
    assert c.get('/api/v1/health').json() == {'db_ready':True}
"""
            subprocess.run([sys.executable, "-c", probe, folder], cwd=DIST.parent.parent,
                           check=True, timeout=30)
