"""Agent Studio API.

Run it:  ./start.sh   then open http://127.0.0.1:8765
Host it: see Dockerfile and render.yaml. STUDIO_DEMO=1 serves a public demo with simulated
agents; real agents need STUDIO_PASSWORD (see render-private.yaml).
"""
import asyncio
import base64
import binascii
import json
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field, model_validator

import claude_runner
import orchestrator
import passwords
import stacks

FRONTEND_DIST = Path(__file__).resolve().parent.parent / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    orchestrator.load_saved()
    yield


app = FastAPI(title="Agent Studio", lifespan=lifespan)

# Public demo: agents are simulated by demo_claude.py, so nothing runs and nothing is billed.
DEMO = os.environ.get("STUDIO_DEMO", "") == "1"
REPO_URL = os.environ.get("STUDIO_REPO_URL", "https://github.com/Pembu/AgentStudio")
DEMO_KEEP_RUNS = 100  # older finished demo builds are dropped from memory
if DEMO:
    claude_runner.CLAUDE_BIN = str(Path(__file__).with_name("demo_claude.py"))

LOCAL_HOSTS = {"127.0.0.1", "localhost"}

# Hosted mode (e.g. Render): extra public hostnames, which need a password unless this is the demo.
# Render sets RENDER_EXTERNAL_HOSTNAME automatically; STUDIO_ALLOWED_HOSTS is a comma-separated list.
PUBLIC_HOSTS = {h.strip().lower() for h in os.environ.get("STUDIO_ALLOWED_HOSTS", "").split(",") if h.strip()}
if os.environ.get("RENDER_EXTERNAL_HOSTNAME"):
    PUBLIC_HOSTS.add(os.environ["RENDER_EXTERNAL_HOSTNAME"].lower())
# The Docker image passes a salted hash (see passwords.py); a plain password works for local testing.
PASSWORD_HASH = os.environ.get("STUDIO_PASSWORD_HASH") or (
    passwords.make_hash(os.environ["STUDIO_PASSWORD"]) if os.environ.get("STUDIO_PASSWORD") else "")

# Builds that may run at once (0 = no limit). Each build runs up to two agents in parallel.
MAX_ACTIVE_RUNS = int(os.environ.get("STUDIO_MAX_ACTIVE_RUNS", "0"))

UNAUTHORIZED = JSONResponse({"detail": "Password required"}, status_code=401,
                            headers={"WWW-Authenticate": 'Basic realm="Agent Studio", charset="UTF-8"'})


def _password_ok(header: str) -> bool:
    """HTTP Basic auth: any username, the password must match STUDIO_PASSWORD."""
    scheme, _, encoded = header.partition(" ")
    if scheme.lower() != "basic":
        return False
    try:
        _, _, given = base64.b64decode(encoded, validate=True).decode().partition(":")
    except (binascii.Error, UnicodeDecodeError):
        return False
    return passwords.check(given, PASSWORD_HASH)


@app.middleware("http")
async def guard(request: Request, call_next):
    """Agents run shell commands, so only accept requests from this machine or a password holder.

    - The Host check blocks DNS-rebinding attacks (a website pointing its domain at 127.0.0.1).
      Public hostnames are accepted only when STUDIO_PASSWORD is set (or in the demo, where agents
      are simulated). Once a password is set, every request needs it, even on localhost.
    - The Origin and Content-Type checks stop other websites open in your browser from
      starting builds with a cross-site POST.
    """
    if request.url.path == "/healthz":  # platform health checks use internal addresses
        return await call_next(request)
    host = (request.headers.get("host") or "").rsplit(":", 1)[0].lower()
    if host not in LOCAL_HOSTS and not (host in PUBLIC_HOSTS and (PASSWORD_HASH or DEMO)):
        return JSONResponse({"detail": "Forbidden host"}, status_code=403)
    if PASSWORD_HASH and not _password_ok(request.headers.get("authorization", "")):
        return UNAUTHORIZED
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if origin and urlparse(origin).hostname not in {host, *LOCAL_HOSTS}:
            return JSONResponse({"detail": "Cross-site request blocked"}, status_code=403)
        if request.url.path == "/api/runs" and not request.headers.get("content-type", "").startswith("application/json"):
            return JSONResponse({"detail": "Content-Type must be application/json"}, status_code=415)
    if not DEMO:
        return await call_next(request)
    # Demo visitors only see their own builds, tracked with an anonymous cookie.
    visitor = request.cookies.get("studio_visitor") or secrets.token_hex(16)
    request.state.visitor = visitor
    response = await call_next(request)
    if "studio_visitor" not in request.cookies:
        response.set_cookie("studio_visitor", visitor, max_age=30 * 86400, httponly=True, samesite="lax",
                            secure=request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https")
    return response


@app.get("/healthz", include_in_schema=False)
def healthz():
    return {"ok": True}


class RunSpec(BaseModel):
    name: str = Field(min_length=1, max_length=60, pattern=r"^[A-Za-z0-9][A-Za-z0-9 _.-]*$")
    idea: str = Field(min_length=10, max_length=4000)
    backend: str
    backend_custom: str = Field("", max_length=200)
    frontend: str
    frontend_custom: str = Field("", max_length=200)
    database: str
    database_custom: str = Field("", max_length=200)
    notes: str = Field("", max_length=2000)
    model: str = ""

    @model_validator(mode="after")
    def check_choices(self):
        for layer, options in (("backend", stacks.BACKENDS), ("frontend", stacks.FRONTENDS),
                               ("database", stacks.DATABASES)):
            choice = getattr(self, layer)
            if choice not in stacks.SPECIAL and not stacks.find(options, choice):
                raise ValueError(f"Unknown {layer}: {choice}")
            if choice == "custom" and not getattr(self, f"{layer}_custom").strip():
                raise ValueError(f"Describe your custom {layer}")
        if self.backend == "none" and self.frontend == "none":
            raise ValueError("Choose at least a backend or a frontend")
        if not stacks.find(stacks.MODELS, self.model):
            raise ValueError(f"Unknown model: {self.model}")
        return self


def _run_or_404(run_id: str) -> orchestrator.Run:
    run = orchestrator.get_run(run_id)
    if run is None:
        raise HTTPException(404, "Run not found")
    return run


@app.get("/api/catalog")
def catalog():
    data = stacks.catalog()
    if DEMO:  # nothing is really built, so every stack can be picked without a warning
        data["toolchains"] = {tool: True for tool in data["toolchains"]}
    return data


@app.get("/api/info")
def info():
    return {"demo": DEMO, "repo_url": REPO_URL}


@app.get("/api/runs")
def list_runs(request: Request):
    if DEMO:
        mine = {r.id for r in orchestrator.all_runs() if getattr(r, "owner", None) == request.state.visitor}
        return [r for r in orchestrator.list_runs() if r["id"] in mine]
    return orchestrator.list_runs()


@app.post("/api/runs", status_code=201)
async def create_run(spec: RunSpec, request: Request):
    if MAX_ACTIVE_RUNS and sum(not r.finished for r in orchestrator.all_runs()) >= MAX_ACTIVE_RUNS:
        raise HTTPException(429, f"{MAX_ACTIVE_RUNS} build(s) already running. Wait or stop one first.")
    if DEMO:
        orchestrator.prune(DEMO_KEEP_RUNS)
    run = orchestrator.start_run(spec.model_dump())
    if DEMO:
        run.owner = request.state.visitor
    return run.snapshot()


@app.get("/api/runs/{run_id}")
def get_run(run_id: str):
    return _run_or_404(run_id).snapshot()


@app.post("/api/runs/{run_id}/cancel")
def cancel_run(run_id: str):
    run = _run_or_404(run_id)
    run.cancel()
    return run.snapshot()


@app.get("/api/runs/{run_id}/stream")
async def stream_run(run_id: str):
    """Server-Sent Events: pushes a fresh snapshot whenever the run changes (at most ~4 per second)."""
    run = _run_or_404(run_id)

    async def events():
        sent = -1
        while True:
            if run.version != sent:
                sent = run.version
                yield f"data: {json.dumps(run.snapshot())}\n\n"
                if run.finished:
                    return
                await asyncio.sleep(0.25)  # throttle bursts of tiny updates
            else:
                await run.wait_for_change(timeout=15)
                if run.version == sent:
                    yield ": keep-alive\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


# Serve the built React app for every non-API path.
@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str):
    if path.startswith("api/"):
        raise HTTPException(404)
    if not FRONTEND_DIST.exists():
        return {"message": "Frontend not built. Run ./start.sh, or `npm run dev` in frontend/."}
    file = (FRONTEND_DIST / path).resolve()
    if path and file.is_file() and file.is_relative_to(FRONTEND_DIST):
        return FileResponse(file)
    return FileResponse(FRONTEND_DIST / "index.html")
