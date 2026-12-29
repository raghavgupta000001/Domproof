"""Durable run state. Every transition holds a row lock and checks the lease."""

import json
import os
import secrets
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Literal

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from pydantic import Field, model_validator

from . import board, pypi, rail
from .lab import SCENARIOS
from .models import intent_site
from .pypi import canonical
from .store import Registry
from .workflow import Inputs, Step, Stop, Strict, Workflow, spec

NAMES = {
    "github": "GitHub repositories",
    "rail": "Indian Railways",
    "jobs": "Python Job Board",
    "pypi": "PyPI package",
    "wikipedia": "Wikipedia search",
    "lab": "Selector repair",
    "booking": "Room booking",
    "timetable": "My timetable",
}
LEASE = int(os.getenv("DOMPROOF_LEASE_SECONDS", "20"))
MAX_ATTEMPTS = 3
TERMINAL = {"cancelled", "completed", "failed", "denied", "expired", "needs_review"}
ROOMS = ("Atlas Hall", "Orion Hall")
READS = ("github", "pypi", "wikipedia", "rail", "jobs", "lab")


class Slot(Strict):
    room: Literal["Atlas Hall", "Orion Hall"]
    date: str = Field(pattern=r"^\d{4}-\d\d-\d\d$")
    time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    seats: int = Field(ge=1, le=40)

    @model_validator(mode="after")
    def validate_date(self):
        datetime.strptime(self.date, "%Y-%m-%d")
        return self


class Request(Strict):
    site: Literal["github", "wikipedia", "rail", "pypi", "jobs", "lab", "booking", "timetable"]
    query: str = ""
    natural: bool = False
    teach: bool = False
    limit: int = Field(default=5, ge=1, le=5)
    case: str = "clean"
    repair: bool = False
    cloud: bool | Literal["confirm"] = False
    booking: Slot | None = None

    @model_validator(mode="after")
    def validate_request(self):
        if self.teach and (
            self.site not in READS
            or self.site == "lab"
            or self.natural
            or self.repair
            or self.cloud
        ):
            raise ValueError("Teaching requires a typed public lookup without assistance")
        if self.cloud and (self.site != "github" or not self.repair or self.natural):
            raise ValueError("Gemini requires a single typed GitHub run with repair enabled")
        if self.natural and intent_site(self.query) != self.site:
            raise Stop("CHOOSE_ONE_PUBLIC_WORKFLOW")
        if self.site in READS:
            Inputs(query=self.query, limit=self.limit)
        elif self.query or self.repair:
            raise ValueError("Unexpected private data")
        if self.site == "rail" and not self.natural:
            rail.search_url(self.query)
        if self.site == "pypi" and not self.natural:
            canonical(self.query)
        if (self.site == "booking") != (self.booking is not None):
            raise ValueError("Invalid booking details")
        if self.case not in SCENARIOS or (self.site != "lab" and self.case != "clean"):
            raise ValueError("Only the lab accepts simulated failures")
        return self


class Decision(Strict):
    approve: bool
    token: str
    version: int
    booking: Slot


class Change(Strict):
    parent: int
    version: int | None = None
    run_id: str | None = None


def template(site):
    if site == "booking":
        from .portal import PROGRAM

        return {"site": site, "label": NAMES[site], "steps": PROGRAM}
    if site not in READS:
        return {"site": site, "label": NAMES[site]}
    return Workflow(
        site=site,
        label={
            "rail": rail.LABEL,
            "pypi": pypi.LABEL,
            "jobs": board.LABEL,
            "wikipedia": "Search Wikipedia",
        }.get(site, "Search GitHub"),
        steps=tuple(Step(op=k, arg=v) for k, v in spec(site)),
    ).model_dump(mode="json")


DDL = """
CREATE TABLE IF NOT EXISTS dp_plans (
 owner text,site text,version int,plan jsonb NOT NULL,reason text NOT NULL,
 created timestamptz DEFAULT now(),PRIMARY KEY(owner,site,version));
CREATE TABLE IF NOT EXISTS dp_runs(
 id text PRIMARY KEY,owner text NOT NULL,request_key text NOT NULL,request jsonb NOT NULL,
 site text NOT NULL,version int NOT NULL,state text NOT NULL DEFAULT 'queued',
 created timestamptz DEFAULT now(),started timestamptz,finished timestamptz,
 lease text, lease_until timestamptz,attempt int DEFAULT 0,
 outbox_at timestamptz DEFAULT now(),approval jsonb,expires timestamptz,approved boolean DEFAULT false,
 result jsonb,error text,patch jsonb,calls int DEFAULT 0,tokens int DEFAULT 0,
 UNIQUE(owner,request_key),FOREIGN KEY (owner,site,version) REFERENCES dp_plans);
ALTER TABLE dp_runs ADD COLUMN IF NOT EXISTS ready_at timestamptz DEFAULT now();
ALTER TABLE dp_runs ADD COLUMN IF NOT EXISTS cloud_usage jsonb;
ALTER TABLE dp_runs ADD COLUMN IF NOT EXISTS cloud_calls int NOT NULL DEFAULT 0;
ALTER TABLE dp_runs ADD COLUMN IF NOT EXISTS cloud_reserved numeric NOT NULL DEFAULT 0;
CREATE INDEX IF NOT EXISTS dp_cloud ON dp_runs(id) WHERE cloud_calls > 0;
CREATE INDEX IF NOT EXISTS dp_owner_runs ON dp_runs(owner,created DESC);
CREATE TABLE IF NOT EXISTS dp_schedules(
 id text PRIMARY KEY, owner text NOT NULL, request_key text NOT NULL, spec jsonb NOT NULL,
 next_at timestamptz, last_run text REFERENCES dp_runs, UNIQUE(owner, request_key));
CREATE INDEX IF NOT EXISTS dp_next ON dp_schedules(next_at) WHERE next_at IS NOT NULL;
CREATE TABLE IF NOT EXISTS dp_clients(
 owner text PRIMARY KEY, digest text UNIQUE NOT NULL, expires timestamptz NOT NULL);
CREATE TABLE IF NOT EXISTS dp_events(
 seq bigserial PRIMARY KEY,run_id text REFERENCES dp_runs(id),name text,ms int,created timestamptz DEFAULT now());
CREATE INDEX IF NOT EXISTS dp_run_events ON dp_events(run_id,seq);
CREATE TABLE IF NOT EXISTS dp_receipts (
 run_id text PRIMARY KEY REFERENCES dp_runs(id), payload jsonb NOT NULL,
 receipt text NOT NULL UNIQUE,created timestamptz DEFAULT now());
"""


async def one(db, query, args=()):
    return await (await db.execute(query, args)).fetchone()


async def event(db, rid, name, ms=None):
    await db.execute("INSERT INTO dp_events(run_id,name,ms) VALUES (%s,%s,%s)", (rid, name, ms))


def now():
    return datetime.now(UTC)


class Jobs:
    def __init__(self, registry=None):
        self.registry = registry or Registry()

    @asynccontextmanager
    async def db(self):
        async with await self.registry.connect() as conn:
            conn.row_factory = dict_row
            yield conn

    async def init(self):
        async with self.db() as db:
            await db.execute("SELECT pg_advisory_xact_lock(733951)")
            await db.execute(DDL)

    async def provision(self, owner):
        async with self.db() as db:
            for site in NAMES:
                await db.execute(
                    """INSERT INTO dp_plans(owner,site,version,plan,reason)
                    VALUES (%s,%s,1,%s,'Original') ON CONFLICT DO NOTHING""",
                    (owner, site, Jsonb(template(site))),
                )

    async def history(self, owner):
        async with self.db() as db:
            return await (
                await db.execute(
                    """SELECT site,version,plan->>'label' AS label,created,reason FROM dp_plans
              WHERE owner=%s ORDER BY version DESC""",
                    (owner,),
                )
            ).fetchall()

    async def change(self, owner, site, change):
        async with self.db() as db:
            await db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (owner + site,))
            head = await one(
                db,
                "SELECT * FROM dp_plans WHERE owner=%s AND site=%s ORDER BY version DESC LIMIT 1",
                (owner, site),
            )
            if not head or head["version"] != change.parent:
                raise Stop("STALE_VERSION")
            if change.run_id and change.version is None:
                row = await one(
                    db,
                    "SELECT * FROM dp_runs WHERE id=%s AND owner=%s AND site=%s",
                    (change.run_id, owner, site),
                )
                if (
                    not row
                    or not row["patch"]
                    or row["state"] != "completed"
                    or row["version"] != change.parent
                    or not row["result"]
                ):
                    raise Stop("UNVERIFIED_PATCH")
                if row["request"].get("teach"):
                    plan = row["patch"]["plan"]
                    if plan["site"] != site:
                        raise Stop("UNVERIFIED_PATCH")
                    reason = "Taught and verified"
                else:
                    plan = {**head["plan"], "label": row["patch"]["to"]}
                    reason = "Verified repair"
                Workflow.model_validate_json(json.dumps(plan))
            elif not change.run_id and change.version and change.version < change.parent:
                old = await one(
                    db,
                    "SELECT plan FROM dp_plans WHERE site=%s AND owner=%s AND version=%s",
                    (site, owner, change.version),
                )
                if not old:
                    raise Stop("VERSION_NOT_FOUND")
                plan = old["plan"]
                reason = f"Restored v{change.version}"
            else:
                raise Stop("INVALID_CHANGE")
            await db.execute(
                "INSERT INTO dp_plans(owner,site,version,plan,reason) VALUES (%s,%s,%s,%s,%s)",
                (owner, site, change.parent + 1, Jsonb(plan), reason),
            )
            return change.parent + 1

    async def enqueue(self, owner, key, request):
        async with self.db() as db:
            return await self.insert(db, owner, key, request)

    async def cancel(self, owner, rid):
        async with self.db() as db:
            row = await one(
                db, "SELECT state FROM dp_runs WHERE id=%s AND owner=%s FOR UPDATE", (rid, owner)
            )
            if not row:
                raise Stop("NOT_FOUND")
            if row["state"] == "cancelled":
                return
            if row["state"] in TERMINAL or await one(
                db, "SELECT 1 FROM dp_receipts WHERE run_id=%s", (rid,)
            ):
                raise Stop("TOO_LATE_TO_CANCEL")
            await db.execute(
                """UPDATE dp_runs SET state='cancelled',lease=NULL,lease_until=NULL,
                    finished=now(),approval=NULL,expires=NULL WHERE id=%s""",
                (rid,),
            )
            await event(db, rid, "cancelled")

    async def insert(self, db, owner, key, request):
        rid = uuid.uuid4().hex
        body = request.model_dump()
        row = await one(
            db,
            """INSERT INTO dp_runs(id,owner,request_key,request,site,version)
         SELECT %s,owner,%s,%s,site,version FROM dp_plans WHERE owner=%s AND site=%s
         ORDER BY version DESC LIMIT 1 ON CONFLICT(owner,request_key) DO NOTHING RETURNING id""",
            (rid, key, Jsonb(body), owner, request.site),
        )
        if not row:
            existing = await one(
                db,
                "SELECT id,request FROM dp_runs WHERE owner=%s AND request_key=%s",
                (owner, key),
            )
            if not existing or body != Request.model_validate(existing["request"]).model_dump():
                raise Stop("IDEMPOTENCY_CONFLICT")
            return existing["id"]
        await event(db, rid, "queued")
        return rid

    async def runs(self, owner, rid=None):
        async with self.db() as db:
            rows = await (
                await db.execute(
                    """SELECT id,site,version,request,state,created,started,finished,attempt,
                result,error,patch,calls,tokens,expires,cloud_calls,cloud_usage,cloud_reserved::float AS cloud_reserved_usd,
                CASE WHEN state='awaiting_approval' THEN approval->>'token' END AS token
                FROM dp_runs WHERE owner=%s AND (%s::text IS NULL OR id=%s)
                ORDER BY created DESC LIMIT 100""",
                    (owner, rid, rid),
                )
            ).fetchall()
        for row in rows:
            row.update(trace_id=row["id"], cloud_cost_usd=None if row["cloud_calls"] else 0)
        if rid and not rows:
            raise Stop("NOT_FOUND")
        return rows

    async def events(self, owner, rid, after=0):
        async with self.db() as db:
            return await (
                await db.execute(
                    """SELECT e.seq,e.name,e.ms,e.created FROM dp_events e
            JOIN dp_runs r ON r.id=e.run_id WHERE r.owner=%s AND r.id=%s AND e.seq>%s ORDER BY e.seq""",
                    (owner, rid, after),
                )
            ).fetchall()

    async def decide(self, owner, rid, decision):
        async with self.db() as db:
            row = await one(
                db, "SELECT * FROM dp_runs WHERE id=%s AND owner=%s FOR UPDATE", (rid, owner)
            )
            if not row:
                raise Stop("NOT_FOUND")
            if row["state"] != "awaiting_approval" or row["expires"] <= now():
                raise Stop("STALE_APPROVAL")
            if (
                row["approval"] != decision.model_dump(exclude={"approve"})
                or row["request"]["booking"] != decision.booking.model_dump()
            ):
                raise Stop("CHANGED_APPROVAL")
            if decision.approve:
                await db.execute(
                    "UPDATE dp_runs SET approved=true,state='queued',outbox_at=now(),ready_at=now(),attempt=0 WHERE id=%s",
                    (rid,),
                )
                await event(db, rid, "approved")
            else:
                await db.execute(
                    "UPDATE dp_runs SET state='denied',finished=now() WHERE id=%s", (rid,)
                )
                await event(db, rid, "denied")

    async def dispatch(self, send):
        # outbox_at is committed in the same row as the state transition. A lost
        # Redis stream can be recreated because queued jobs become eligible again.
        async with self.db() as db:
            expired = await (
                await db.execute("""UPDATE dp_runs SET state='expired',finished=now()
            WHERE state='awaiting_approval' AND expires<=now() RETURNING id""")
            ).fetchall()
            for row in expired:
                await event(db, row["id"], "expired")
            rows = await (
                await db.execute("""SELECT id FROM dp_runs WHERE
                (state='queued' AND outbox_at<=now()) OR (state='running' AND lease_until<=now() AND outbox_at<=now())
                ORDER BY created LIMIT 10 FOR UPDATE SKIP LOCKED""")
            ).fetchall()
            for row in rows:
                await send(row["id"])
                await db.execute(
                    "UPDATE dp_runs SET outbox_at=now()+interval '30 seconds' WHERE id=%s",
                    (row["id"],),
                )

    async def claim(self, rid):
        async with self.db() as db:
            row = await one(db, "SELECT * FROM dp_runs WHERE id=%s FOR UPDATE", (rid,))
            if (
                not row
                or row["state"] not in ("queued", "running")
                or row["ready_at"] > now()
                or (row["state"] == "running" and row["lease_until"] > now())
            ):
                return None
            if row["attempt"] >= MAX_ATTEMPTS:
                await db.execute(
                    "UPDATE dp_runs SET state=%s,error='ATTEMPT_LIMIT',finished=now() WHERE id=%s",
                    ("needs_review" if row["approved"] else "failed", rid),
                )
                await event(db, rid, "attempt_limit")
                return None
            lease = secrets.token_hex(16)
            job = await one(
                db,
                """UPDATE dp_runs SET attempt=attempt+1,state='running',lease=%s,
                started=coalesce(started,now()),lease_until=now()+%s*interval '1 second',outbox_at=now()
                WHERE id=%s RETURNING *""",
                (lease, LEASE, rid),
            )
            job["plan"] = (
                await one(
                    db,
                    "SELECT plan FROM dp_plans WHERE owner=%s AND site=%s AND version=%s",
                    (job["owner"], job["site"], job["version"]),
                )
            )["plan"]
            await event(db, rid, "recovered" if row["state"] == "running" else "started")
            return job

    @asynccontextmanager
    async def locked(self, job):
        async with self.db() as db:
            row = await one(
                db,
                """SELECT * FROM dp_runs WHERE id=%s AND state='running'
                AND lease=%s AND lease_until>clock_timestamp() FOR UPDATE""",
                (job["id"], job["lease"]),
            )
            if not row:
                raise Stop("STALE_LEASE")
            yield db, row

    async def reserve_cloud(self, job, ceiling, budget):
        """Charge before sending, including timeouts. Never bill a redelivery twice."""
        async with self.locked(job) as (db, row):
            if not row["request"].get("cloud") or row["site"] != "github" or row["cloud_calls"]:
                raise Stop("CLOUD_NOT_ALLOWED")
            await db.execute("SELECT pg_advisory_xact_lock(733952)")
            spent = await one(
                db, "SELECT coalesce(sum(cloud_reserved),0) AS usd FROM dp_runs WHERE cloud_calls>0"
            )
            if ceiling <= 0 or spent["usd"] + ceiling > budget:
                raise Stop("BUDGET_EXHAUSTED")
            await db.execute(
                "UPDATE dp_runs SET cloud_calls=1,cloud_reserved=%s WHERE id=%s",
                (ceiling, row["id"]),
            )
            await event(db, row["id"], "cloud_reserved")

    async def heartbeat(self, job):
        async with self.locked(job) as (db, _):
            await db.execute(
                "UPDATE dp_runs SET lease_until=now()+%s*interval '1 second' WHERE id=%s",
                (LEASE, job["id"]),
            )

    async def step(self, job, name, ms):
        async with self.locked(job) as (db, _):
            await event(db, job["id"], name, ms)

    async def submit(self, job, preview):
        """Local portal transaction. Receipt survives a worker crash before finish()."""
        rid = job["id"]
        async with self.locked(job) as (db, row):
            approval = row["approval"]
            if (
                not row["approved"]
                or approval["version"] != row["version"]
                or approval["booking"] != preview
                or row["request"]["booking"] != preview
            ):
                raise Stop("CHANGED_APPROVAL")
            old = await one(db, "SELECT * FROM dp_receipts WHERE run_id=%s", (rid,))
            if old:
                if old["payload"] != preview:
                    raise Stop("UNKNOWN_EFFECT")
                return old["receipt"]
            if row["expires"] <= now():
                raise Stop("EXPIRED_APPROVAL")
            receipt = "DP-" + secrets.token_hex(6).upper()
            await db.execute(
                "INSERT INTO dp_receipts(run_id,payload,receipt) VALUES(%s,%s,%s)",
                (rid, Jsonb(preview), receipt),
            )
            await event(db, rid, "receipt_saved")
            return receipt

    async def finish(self, job, state, usage, *, result=None, error=None, patch=None):
        async with self.locked(job) as (db, row):
            rid = job["id"]
            if state == "awaiting_approval":
                proof = {
                    "token": secrets.token_hex(16),
                    "version": row["version"],
                    "booking": row["request"]["booking"],
                }
                await db.execute(
                    "UPDATE dp_runs SET approval=%s,expires=now()+interval '10 minutes' WHERE id=%s",
                    (Jsonb(proof), rid),
                )
            await db.execute(
                """UPDATE dp_runs SET state=%s,lease=NULL,lease_until=NULL,
                finished=CASE WHEN %s THEN now() ELSE NULL END,
                ready_at=CASE WHEN %s THEN now()+attempt*interval '2 seconds' ELSE now() END,
                outbox_at=now()+attempt*interval '2 seconds',result=%s,error=%s,patch=%s,
                calls=calls+%s,tokens=tokens+%s,cloud_usage=coalesce(%s,cloud_usage) WHERE id=%s""",
                (
                    state,
                    state in TERMINAL,
                    state == "queued",
                    Jsonb(result),
                    error,
                    Jsonb(patch),
                    usage.calls,
                    usage.tokens,
                    Jsonb(usage.cloud) if usage.cloud else None,
                    rid,
                ),
            )
            await event(db, rid, "retry" if state == "queued" else state)
