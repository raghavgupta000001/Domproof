"""Same-origin dashboard and local pilot API."""

import asyncio
import hashlib
import re
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header, Response, WebSocket, WebSocketDisconnect
from fastapi import Request as HTTPRequest
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from .jobs import NAMES, TERMINAL, Change, Decision, Jobs, Request
from .models import intent_site
from .telemetry import span
from .workflow import Stop, Strict

COOKIE = "domproof_session"
jobs = Jobs()


@asynccontextmanager
async def startup(app):
    await jobs.init()
    yield


app = FastAPI(title="Domproof", version="0.5.0", lifespan=startup)
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver", "[::1]"]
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
        {"error": str(exc)}, {"SESSION_REQUIRED": 401, "NOT_FOUND": 404}.get(str(exc), 409)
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
    rid = await jobs.enqueue(owner(req), idempotency_key, data)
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
