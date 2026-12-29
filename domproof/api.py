"""Same-origin dashboard and local pilot API."""

import asyncio
import hashlib
import os
import re
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header, Response, WebSocket, WebSocketDisconnect
from fastapi import Request as HTTPRequest
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError
from redis.exceptions import RedisError

from . import insights, scheduling
from .jobs import NAMES, TERMINAL, Change, Decision, Jobs, Request, one
from .models import intent_site
from .telemetry import span
from .workflow import Stop, Strict

COOKIE = "domproof_session"
jobs = Jobs()


@asynccontextmanager
async def startup(app):
    await jobs.init()
    async with scheduling.redis_client() as redis:
        yield {"redis": redis}


app = FastAPI(title="Domproof", version="1.1.0", lifespan=startup)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "api", "testserver", "[::1]"]
)


def same_origin(req):
    return req.headers.get("origin") in (
        None,
        "http://" + req.headers["host"],
        "https://" + req.headers["host"],
    )


def identity(token):
    if not token or not re.fullmatch("[0-9a-f]{64}", token):
        raise Stop("SESSION_REQUIRED")
    return hashlib.sha256(token.encode()).hexdigest()


def owner(req):
    return identity(req.cookies.get(COOKIE))


@app.middleware("http")
async def restrict(req: HTTPRequest, call_next):
    if req.url.hostname == "api" and req.url.path != "/metrics":
        return JSONResponse({"error": "NOT_FOUND"}, 404)
    if req.method != "GET" and not same_origin(req):
        return JSONResponse({"error": "ORIGIN_DENIED"}, 403)
    resp = await call_next(req)
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


@app.exception_handler(Stop)
async def error(req, exc):
    return JSONResponse(
        {"error": str(exc)},
        {
            "SESSION_REQUIRED": 401,
            "NOT_FOUND": 404,
            "RATE_LIMITED": 429,
            "QUEUE_UNAVAILABLE": 503,
        }.get(str(exc), 409),
    )


@app.exception_handler(RequestValidationError)
async def invalid(req, exc):
    return JSONResponse({"error": "INVALID_INPUT"}, 422)


@app.get("/api/session")
async def session(req: HTTPRequest, response: Response):
    token = req.cookies.get(COOKIE) or secrets.token_hex(32)
    who = identity(token)
    await jobs.provision(who)
    response.set_cookie(COOKIE, token, httponly=True, samesite="strict", max_age=2592000)
    return {"workspace": who[:8], "workflows": NAMES, "version": app.version}


@app.get("/api/insights")
async def insights_report(req: HTTPRequest):
    return await insights.report(jobs, owner(req))


@app.get("/metrics", include_in_schema=False)
async def metrics(req: HTTPRequest):
    token = os.getenv("DOMPROOF_METRICS_TOKEN", "")
    if path := os.getenv("DOMPROOF_METRICS_FILE"):
        token = Path(path).read_text().strip()
    if len(token) < 32 or not secrets.compare_digest(
        req.headers.get("authorization", "").encode(), ("Bearer " + token).encode()
    ):
        raise Stop("NOT_FOUND")
    return PlainTextResponse(insights.prometheus(await insights.stats(jobs, None)))


@app.get("/api/workflows")
async def history(req: HTTPRequest):
    return await jobs.history(owner(req))


@app.post("/api/workflows/{site}/versions")
async def revision(site: str, change: Change, req: HTTPRequest):
    return {"version": await jobs.change(owner(req), site, change)}


class Command(Strict):
    prompt: str


@app.post("/api/runs", status_code=202)
async def start(
    data: Request | Command,
    req: HTTPRequest,
    idempotency_key: str = Header(min_length=1, max_length=128),
):
    if isinstance(data, Command):
        try:
            data = Request(site=intent_site(data.prompt), query=data.prompt, natural=True)
        except ValidationError as exc:
            raise Stop("PUBLIC_QUERY_REQUIRED") from exc
    who = owner(req)
    await throttle(req, who)
    if idempotency_key.startswith(("mcp:", "schedule:")):
        raise Stop("RESERVED_KEY")
    rid = await jobs.enqueue(who, idempotency_key, data)
    with span(rid, "api.accept"):
        return {"id": rid, "trace_id": rid}


@app.get("/api/runs")
async def index(req: HTTPRequest):
    return await jobs.runs(owner(req))


@app.get("/api/runs/{rid}")
async def detail(rid: str, req: HTTPRequest):
    who = owner(req)
    data = (await jobs.runs(who, rid))[0]
    data["events"] = await jobs.events(who, rid)
    return data


@app.post("/api/runs/{rid}/decision")
async def decide(rid: str, data: Decision, req: HTTPRequest):
    await jobs.decide(owner(req), rid, data)
    return {"id": rid}


async def throttle(req, who):
    try:
        if not await scheduling.admit(req.state.redis, who):
            raise Stop("RATE_LIMITED")
    except RedisError as exc:
        raise Stop("QUEUE_UNAVAILABLE") from exc


@app.post("/api/runs/{rid}/cancel")
async def cancel(rid: str, req: HTTPRequest):
    await jobs.cancel(owner(req), rid)
    return {"id": rid}


@app.post("/api/schedules", status_code=201)
async def schedule(
    spec: scheduling.Schedule,
    req: HTTPRequest,
    idempotency_key: str = Header(min_length=1, max_length=128),
):
    who = owner(req)
    await throttle(req, who)
    sid = await scheduling.create(jobs, who, idempotency_key, spec)
    # The worker also reconciles due entries if this hint is lost.
    try:
        await req.state.redis.zadd(scheduling.DUE, {sid: spec.start.timestamp()}, nx=True)
    except RedisError:
        pass
    return {"id": sid}


@app.get("/api/schedules")
async def schedules(req: HTTPRequest):
    return await scheduling.upcoming(jobs, owner(req))


@app.post("/api/schedules/{sid}/cancel")
async def unschedule(sid: str, req: HTTPRequest):
    await scheduling.cancel(jobs, owner(req), sid)
    try:
        await req.state.redis.zrem(scheduling.DUE, sid)
    except RedisError:
        pass  # The database cancellation still fences any stale entry.
    return {"id": sid}


@app.post("/api/client/{action}")
async def client(action: str, req: HTTPRequest):
    who = owner(req)
    async with jobs.db() as db:
        if action == "revoke":
            await db.execute("DELETE FROM dp_clients WHERE owner=%s", (who,))
            return {"revoked": True}
        if action != "issue":
            raise Stop("NOT_FOUND")
        token = "dp_" + secrets.token_hex(32)
        await db.execute(
            """INSERT INTO dp_clients(owner,digest,expires) VALUES (%s,%s,now()+interval '24 hours')
            ON CONFLICT(owner) DO UPDATE SET digest=excluded.digest,expires=excluded.expires""",
            (who, hashlib.sha256(token.encode()).hexdigest()),
        )
        return {"token": token}


async def client_owner(req):
    auth = req.headers.get("authorization", "")
    if not re.fullmatch("Bearer dp_[a-f0-9]{64}", auth):
        raise Stop("SESSION_REQUIRED")
    async with jobs.db() as db:
        row = await one(
            db,
            "SELECT owner FROM dp_clients WHERE digest=%s AND expires>now()",
            (hashlib.sha256(auth[7:].encode()).hexdigest(),),
        )
    if not row:
        raise Stop("SESSION_REQUIRED")
    return row["owner"]


@app.post("/api/mcp/runs", status_code=202)
async def client_start(
    data: Request, req: HTTPRequest, idempotency_key: str = Header(min_length=1, max_length=128)
):
    who = await client_owner(req)
    if data.natural or data.repair or data.case != "clean":
        raise Stop("TYPED_ONLY")
    await throttle(req, who)
    return {"id": await jobs.enqueue(who, "mcp:" + idempotency_key, data)}


@app.get("/api/mcp/runs/{rid}")
async def client_status(rid: str, req: HTTPRequest):
    who = await client_owner(req)
    async with jobs.db() as db:
        row = await one(
            db,
            """SELECT id,site,state,error,result,version FROM dp_runs
            WHERE owner=%s AND id=%s AND starts_with(request_key,'mcp:')""",
            (who, rid),
        )
    if not row:
        raise Stop("NOT_FOUND")
    return row


@app.websocket("/api/runs/{rid}/events")
async def stream(ws: WebSocket, rid: str, after: int = 0):
    if not same_origin(ws):
        return await ws.close(code=1008)
    try:
        who = owner(ws)
        await jobs.runs(who, rid)
    except Stop:
        return await ws.close(code=1008)
    await ws.accept()
    previous = None
    try:
        while True:
            run = (await jobs.runs(who, rid))[0]
            events = await jobs.events(who, rid, after)
            if events or run["state"] != previous:
                previous = run["state"]
                await ws.send_json(jsonable_encoder({"run": run, "events": events}))
                if events:
                    after = events[-1]["seq"]
                if run["state"] in TERMINAL:
                    return await ws.close()
            try:
                msg = await asyncio.wait_for(ws.receive(), timeout=0.55)
                if msg["type"] == "websocket.disconnect":
                    return
            except TimeoutError:
                pass
    except WebSocketDisconnect:
        return


if Path("frontend/dist").is_dir():
    app.mount("/", StaticFiles(directory="frontend/dist", html=True), name="dashboard")
