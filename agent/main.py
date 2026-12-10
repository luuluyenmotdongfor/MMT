"""Local child UI: one-second counter and 60-second heartbeat with push wakeups."""

import asyncio
from contextlib import asynccontextmanager
import hmac
import os
import secrets
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from agent.core import Agent, AgentError
from agent.local_store import agent_db_path, prepare_store
from shared.common import ROOT
from server.security import same_origin
from shared.family import RequestDetails
from shared.retention import cleanup, loop as retention_loop


async def counter_loop(agent, wake):
    while True:
        await asyncio.sleep(1)
        if getattr(agent, 'gate', None) and not agent.gate.ready():
            await asyncio.to_thread(agent.fail_stop)
            continue
        await asyncio.to_thread(agent.tick)
        if agent.enforcer:
            pending = agent.enforcer.pending
            await asyncio.to_thread(agent.enforcer.step)
            if pending and pending['kind'] == 'remote' and agent.enforcer.pending is not pending:
                wake.set()


async def sync_loop(agent, wake):
    while True:
        wake.clear()
        if agent.mode == 'windows' and agent.snapshot()['paired'] and (not getattr(agent, 'gate', None) or agent.gate.ready()):
            from agent.dns_guard import check_dns
            warning = await asyncio.to_thread(check_dns)
            if warning and warning != getattr(agent, 'dns_warning', ''):
                with agent.db.connect(write=True) as c:
                    c.execute('INSERT INTO activity_events(at,state) VALUES(?,?)',
                              (__import__('time').time(), 'dns_config_changed'))
            agent.dns_warning = warning
        await asyncio.to_thread(agent.sync)
        bridge = getattr(agent, 'bridge', None)
        if bridge and bridge.gate.ready():
            bridge.set_feedback(agent.snapshot()['requests'])
        try:
            await asyncio.wait_for(wake.wait(), timeout=60)
        except asyncio.TimeoutError:
            pass


@asynccontextmanager
async def lifespan(app):
    url = os.getenv("MMT_SERVER_URL", "http://127.0.0.1:8000").rstrip("/")
    parsed = urlparse(url)
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username
        or parsed.path
        or parsed.query
        or parsed.fragment
        or (
            parsed.scheme == "http"
            and parsed.hostname not in ("127.0.0.1", "localhost")
        )
    ):
        raise ValueError("Use HTTPS for a remote server; HTTP is limited to loopback.")
    mode = os.getenv("MMT_ACTIVITY_MODE", "demo")
    bridge = getattr(app.state, 'bridge', None)
    if mode == 'windows' and os.name == 'nt' and bridge is None:
        raise RuntimeError('Windows agent cần chạy qua Service và Tray, không chạy user-session cũ.')
    if bridge:
        from agent.service_runtime import RemoteActivity
        activity = RemoteActivity(bridge)
    else:
        activity = None
    path = agent_db_path(mode)
    if bridge:
        prepare_store(path)
    app.state.agent = Agent(
        path,
        url,
        mode=mode,
        activity=activity,
        idle_seconds=int(os.getenv("MMT_IDLE_SECONDS", "300")),
    )
    app.state.agent.gate = bridge.gate if bridge else None
    app.state.agent.bridge = bridge
    app.state.agent.dns_warning = ''
    if mode == "windows":
        from agent.apps import AppTracker
        from agent.windows_apps import WindowsApplications
        from agent.enforcement import Enforcer
        from agent.notice import DesktopNotice
        from agent.windows_control import lock_workstation
        from agent.dns_proxy import DNSProxy

        if bridge:
            from agent.service_runtime import RemoteNotice, RemoteApplications
            notice, provider = RemoteNotice(bridge), RemoteApplications(bridge)
        else:
            notice, provider = DesktopNotice(), WindowsApplications()
        app.state.agent.apps = AppTracker(app.state.agent, provider)
        app.state.agent.enforcer = Enforcer(app.state.agent, notice,
            bridge.request_lock if bridge else lock_workstation)
        if not bridge:
            notice.start()
        port = int(os.getenv("MMT_DNS_PORT", "53"))
        if port:
            def blocked(domain, reason, actor):
                from shared.events import domain_subject
                try:
                    subject = domain_subject(domain)
                except ValueError:
                    # An internal name has no public suffix suitable for the event log.
                    subject = None
                if subject:
                    app.state.agent.add_event('blocked_domain', subject)
                if bridge:
                    bridge.web_blocked(subject, reason, actor)
            app.state.agent.dns = DNSProxy(
                (lambda: app.state.agent.web_policy() if bridge.gate.ready() else {}) if bridge else app.state.agent.web_policy,
                port=port,
                upstream=(os.getenv("MMT_DNS_UPSTREAM", "1.1.1.1"), 53),
                local_datetime=app.state.agent.trusted_clock.local_datetime,
                on_block=blocked,
                on_query=lambda domain: app.state.agent.add_event('domain_query',domain),
            )
            app.state.agent.dns.start()
    app.state.csrf = secrets.token_urlsafe(24)
    cleanup(app.state.agent.db, "agent")
    from agent.push import watch

    wake = asyncio.Event()
    tasks = [
        asyncio.create_task(counter_loop(app.state.agent, wake)),
        asyncio.create_task(sync_loop(app.state.agent, wake)),
        asyncio.create_task(watch(app.state.agent, wake)),
        asyncio.create_task(retention_loop(app.state.agent.db, "agent")),
    ]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if app.state.agent.enforcer:
            app.state.agent.enforcer.notice.close()
        if app.state.agent.dns:
            await asyncio.to_thread(app.state.agent.dns.close)


app = FastAPI(
    title="MMT - Child Agent", lifespan=lifespan, docs_url=None, redoc_url=None
)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
)
app.mount("/assets", StaticFiles(directory=ROOT / "dashboard"), name="assets")


@app.middleware("http")
async def browser_headers(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


def protected(request: Request):
    same_origin(request)
    if not hmac.compare_digest(
        request.headers.get("x-csrf-token", ""), request.app.state.csrf
    ):
        raise HTTPException(403, "Hãy tải lại trang của con rồi thử lại.")


class Pair(BaseModel):
    child_acknowledged: bool = Field(strict=True)
    code: str = Field(pattern=r"^[0-9A-Fa-f]{8}$")


class Timer(BaseModel):
    active: bool = Field(strict=True)


class ExtraTime(RequestDetails):
    pass


class Acknowledgement(BaseModel):
    acknowledged: bool = Field(strict=True)


class UninstallPassword(BaseModel):
    password: str = Field(min_length=1,max_length=128)


@app.exception_handler(AgentError)
async def agent_error(request, error):
    from fastapi.responses import JSONResponse

    return JSONResponse(status_code=400, content={"detail": str(error)})


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(ROOT / "dashboard/child.html")


@app.get("/api/state")
def state(request: Request):
    return {**request.app.state.agent.snapshot(), "csrf": request.app.state.csrf}


@app.post("/api/pair", dependencies=[Depends(protected)])
def pair(body: Pair, request: Request):
    request.app.state.agent.pair(body.code.upper(), body.child_acknowledged)
    return {"ok": True}


@app.post("/api/timer", dependencies=[Depends(protected)])
def timer(body: Timer, request: Request):
    request.app.state.agent.set_active(body.active)
    return {"ok": True}


@app.post("/api/requests", dependencies=[Depends(protected)])
def request_time(body: ExtraTime, request: Request):
    return {
        "id": request.app.state.agent.add_request(
            body.minutes, body.reason, body.kind, body.app_id
        )
    }


@app.post("/api/transparency", dependencies=[Depends(protected)])
def acknowledge(body: Acknowledgement, request: Request):
    request.app.state.agent.acknowledge(body.acknowledged)
    return {"ok": True}


@app.post('/api/uninstall/authorize', dependencies=[Depends(protected)])
def local_uninstall(body: UninstallPassword, request: Request):
    request.app.state.agent.authorize_uninstall(body.password)
    return {'ok':True,'next':'Run scripts/uninstall_authorized.py as Administrator within 10 minutes.'}


@app.get('/api/uninstall/status')
def uninstall_status(request: Request):
    agent=request.app.state.agent
    with agent.db.connect() as c:
        return {'authorized':agent.get(c,'uninstall_authorized_until',0)>__import__('time').time()}


@app.post("/api/control/defer", dependencies=[Depends(protected)])
def defer_lock(request: Request):
    controller = request.app.state.agent.enforcer
    if not controller:
        raise HTTPException(409, "Chỉ agent Windows có tính năng khóa màn hình.")
    controller.defer()
    return {"ok": True, "seconds": 600}
