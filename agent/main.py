"""Local child UI and two loops: counter every second, heartbeat every 5 seconds."""
import asyncio
from contextlib import asynccontextmanager
import hmac
import os
import secrets
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from agent.core import Agent, AgentError
from mmt_common import ROOT
from server.security import same_origin


async def counter_loop(agent):
    while True:
        await asyncio.sleep(1)
        await asyncio.to_thread(agent.tick)


async def sync_loop(agent):
    while True:
        await asyncio.to_thread(agent.sync)
        await asyncio.sleep(5)


@asynccontextmanager
async def lifespan(app):
    url = os.getenv("MMT_SERVER_URL", "http://127.0.0.1:8000").rstrip("/")
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or parsed.hostname not in ("127.0.0.1", "localhost") or parsed.username or parsed.path:
        raise ValueError("M2 accepts a loopback HTTP(S) server URL only, for example http://127.0.0.1:8000")
    app.state.agent = Agent(os.getenv("MMT_AGENT_DB", ROOT / "data/agent.sqlite3"), url)
    app.state.csrf = secrets.token_urlsafe(24)
    tasks = [asyncio.create_task(counter_loop(app.state.agent)), asyncio.create_task(sync_loop(app.state.agent))]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(title="MMT - Child Agent", lifespan=lifespan, docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
app.mount("/assets", StaticFiles(directory=ROOT / "web"), name="assets")


@app.middleware("http")
async def browser_headers(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def protected(request: Request):
    same_origin(request)
    if not hmac.compare_digest(request.headers.get("x-csrf-token", ""), request.app.state.csrf):
        raise HTTPException(403, "Hãy tải lại trang của con rồi thử lại.")


class Pair(BaseModel):
    code: str = Field(pattern=r"^[0-9A-Fa-f]{8}$")


class Timer(BaseModel):
    active: bool = Field(strict=True)


class ExtraTime(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    minutes: int = Field(ge=1, le=120, strict=True)
    reason: str = Field(min_length=3, max_length=300)


@app.exception_handler(AgentError)
async def agent_error(request, error):
    from fastapi.responses import JSONResponse
    return JSONResponse(status_code=400, content={"detail": str(error)})


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(ROOT / "web/child.html")


@app.get("/api/state")
def state(request: Request):
    return {**request.app.state.agent.snapshot(), "csrf": request.app.state.csrf}


@app.post("/api/pair", dependencies=[Depends(protected)])
def pair(body: Pair, request: Request):
    request.app.state.agent.pair(body.code.upper())
    return {"ok": True}


@app.post("/api/timer", dependencies=[Depends(protected)])
def timer(body: Timer, request: Request):
    request.app.state.agent.set_active(body.active)
    return {"ok": True}


@app.post("/api/requests", dependencies=[Depends(protected)])
def request_time(body: ExtraTime, request: Request):
    return {"id": request.app.state.agent.add_request(body.minutes, body.reason)}
