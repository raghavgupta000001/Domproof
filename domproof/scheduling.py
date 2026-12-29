"""Redis indexes deadlines and limits admissions. PostgreSQL owns each occurrence."""

import os
import uuid
from datetime import UTC, datetime, timedelta

from psycopg.types.json import Jsonb
from pydantic import Field, model_validator
from redis.asyncio import Redis

from .jobs import Jobs, Request, now, one
from .workflow import Stop, Strict

DUE = "dp:scheduled"
# Use the server clock and atomically update the fractional token balance.
BUCKET = """
local t = redis.call('TIME')
local now = tonumber(t[1]) + tonumber(t[2])/1000000
local state = redis.call('HMGET', KEYS[1], 'balance', 'updated')
local capacity = tonumber(ARGV[1])
local elapsed = math.max(0, now - tonumber(state[2] or now))
local balance = math.min(capacity, tonumber(state[1] or capacity) + elapsed*capacity/60)
if balance < 1 then return 0 end
redis.call('HSET', KEYS[1], 'balance', balance-1, 'updated', now)
redis.call('EXPIRE', KEYS[1], 120)
return 1
"""


async def admit(redis: Redis, owner: str, capacity=30):
    return bool(await redis.eval(BUCKET, 1, "dp:bucket:" + owner, capacity))


class Schedule(Strict):
    request: Request
    start_at: str
    every_minutes: int | None = Field(default=None, ge=1, le=525600)

    @property
    def start(self):
        stamp = datetime.fromisoformat(self.start_at)
        if stamp.tzinfo is None:
            raise ValueError("Include a time zone")
        return stamp.astimezone(UTC)

    @model_validator(mode="after")
    def check(self):
        if (
            self.request.site == "booking"
            or self.request.natural
            or self.request.cloud
            or self.request.teach
        ):
            raise ValueError("Schedule typed reads only")
        if not 2000 <= self.start.year <= 2100:
            raise ValueError("Invalid year")
        return self


async def create(jobs: Jobs, owner, key, spec: Schedule):
    async with jobs.db() as db:
        await db.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (owner,))
        old = await one(
            db, "SELECT id,spec FROM dp_schedules WHERE owner=%s AND request_key=%s", (owner, key)
        )
        if old:
            if Schedule.model_validate(old["spec"]) != spec:
                raise Stop("IDEMPOTENCY_CONFLICT")
            return old["id"]
        if spec.start <= now():
            raise Stop("CHOOSE_FUTURE_TIME")
        if (
            await one(
                db,
                "SELECT count(*) AS n FROM dp_schedules WHERE owner=%s AND next_at IS NOT NULL",
                (owner,),
            )
        )["n"] >= 20:
            raise Stop("SCHEDULE_LIMIT")
        sid = uuid.uuid4().hex
        await db.execute(
            "INSERT INTO dp_schedules(id,owner,request_key,spec,next_at) VALUES (%s,%s,%s,%s,%s)",
            (sid, owner, key, Jsonb(spec.model_dump()), spec.start),
        )
        return sid


async def upcoming(jobs, owner):
    async with jobs.db() as db:
        return await (
            await db.execute(
                "SELECT id,spec,next_at,last_run FROM dp_schedules WHERE owner=%s AND next_at IS NOT NULL ORDER BY next_at",
                (owner,),
            )
        ).fetchall()


async def cancel(jobs, owner, sid):
    async with jobs.db() as db:
        if not await one(
            db,
            "UPDATE dp_schedules SET next_at=NULL WHERE id=%s AND owner=%s RETURNING id",
            (sid, owner),
        ):
            raise Stop("NOT_FOUND")


async def reconcile(jobs, redis):
    # Rebuild the near-term index after Redis loss or a crash between commit and ZADD.
    async with jobs.db() as db:
        rows = await (
            await db.execute(
                "SELECT id,next_at FROM dp_schedules WHERE next_at<=now()+interval '1 minute'"
            )
        ).fetchall()
    if rows:
        await redis.zadd(DUE, {r["id"]: r["next_at"].timestamp() for r in rows})


async def fire(jobs, redis, sid):
    async with jobs.db() as db:
        row = await one(db, "SELECT * FROM dp_schedules WHERE id=%s FOR UPDATE", (sid,))
        if not row or not row["next_at"]:
            return None
        due = row["next_at"]
        stamp = now()
        if due > stamp:
            return due
        if not await admit(redis, row["owner"]):
            return stamp + timedelta(seconds=2)
        spec = Schedule.model_validate(row["spec"])
        # A single transaction prevents duplicate fires across workers and redelivery.
        key = f"schedule:{sid}:{due.isoformat()}"
        rid = await jobs.insert(db, row["owner"], key, spec.request)
        following = None
        if spec.every_minutes:
            interval = timedelta(minutes=spec.every_minutes)
            following = due + interval * (1 + (stamp - due) // interval)
        await db.execute(
            "UPDATE dp_schedules SET next_at=%s,last_run=%s WHERE id=%s", (following, rid, sid)
        )
        return following


async def tick(jobs, redis):
    for sid in await redis.zrangebyscore(DUE, "-inf", now().timestamp(), start=0, num=32):
        following = await fire(jobs, redis, sid)
        if following:
            await redis.zadd(DUE, {sid: following.timestamp()})
        else:
            await redis.zrem(DUE, sid)


def redis_client():
    return Redis.from_url(
        os.getenv("DOMPROOF_REDIS", "redis://127.0.0.1:55439"),
        decode_responses=True,
        socket_timeout=4,
    )
