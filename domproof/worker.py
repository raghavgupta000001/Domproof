"""Redis Streams delivery with PostgreSQL fencing, outbox and effect reconciliation."""

import asyncio
import contextlib
import json
import logging
import os
import uuid

from playwright.async_api import Error
from redis.exceptions import RedisError, ResponseError

from . import portal, scheduling
from .browser import browser, run
from .jobs import LEASE, MAX_ATTEMPTS, READS, Jobs
from .models import route_request
from .scheduling import redis_client
from .telemetry import Usage, span, usage
from .workflow import Inputs, Stop, Workflow

logger = logging.getLogger(__name__)
STREAM = "dp:run"
GROUP = "workers"
RETRY = {"TIMEOUT", "NETWORK_FAILURE", "HTTP_502", "HTTP_503", "HTTP_504", "BROWSER_ERROR"}


async def perform(jobs, job, instance, meter, *, visit=portal.visit):
    async def observe(name, ms):
        await jobs.step(job, name, ms)

    req = job["request"]
    site = job["site"]
    if site not in READS:
        data = await visit(instance, job, observe)
        if site == "timetable":
            return await jobs.finish(job, "completed", meter, result=data)
        if not job["approved"]:
            return await jobs.finish(job, "awaiting_approval", meter)
        receipt = await jobs.submit(job, data)
        return await jobs.finish(job, "completed", meter, result=[{"name": "Receipt " + receipt}])
    plan = Workflow.model_validate_json(json.dumps(job["plan"]))
    if req.get("natural"):
        selected, inputs = await route_request(req["query"], site)
        if selected != site:
            raise Stop("CHOOSE_ONE_PUBLIC_WORKFLOW")
        await observe("intent_verified", 0)
    else:
        inputs = Inputs(query=req["query"], limit=req["limit"])

    async def reserve(ceiling, budget):
        await jobs.reserve_cloud(job, ceiling, budget)

    if req.get("teach"):
        recorded = await run(instance, site, inputs, observe=observe)
        if not recorded.results:
            raise Stop("EMPTY_TEACHING_RESULT")
        examples = {
            "github": ("web frameworks", "task queues"),
            "rail": ("12002", "12951"),
            "pypi": ("requests", "fastapi"),
            "jobs": ("latest", "latest"),
            "wikipedia": ("Solar system", "Physics"),
        }
        first, second = examples[site]
        test = Inputs(
            query=second if inputs.query == first else first, limit=2 if inputs.limit == 1 else 1
        )
        await observe("trace_compiled", 0)
        checked = await run(instance, site, test, recorded.plan)
        if checked.plan != recorded.plan or not checked.results:
            raise Stop("REHEARSAL_FAILED")
        await observe("rehearsal_verified", 0)
        return await jobs.finish(
            job,
            "completed",
            meter,
            result=recorded.results,
            patch={"plan": recorded.plan.model_dump(mode="json"), "rehearsal": test.model_dump()},
        )

    outcome = await run(
        instance,
        site,
        inputs,
        plan,
        case=req["case"],
        mode="confirm" if req.get("cloud") == "confirm" else "local" if req["repair"] else "off",
        observe=observe,
        reserve=reserve if req.get("cloud") else None,
    )
    if outcome.method == "gemini_confirmed":
        await observe("gemini_confirmed_field", meter.cloud["elapsed_ms"])
    patch = None
    if outcome.plan != plan and outcome.results:
        first, second = {
            "jobs": ("latest", "latest"),
            "pypi": ("requests", "fastapi"),
        }.get(site, ("web frameworks", "task queues"))
        other = Inputs(
            query=first if inputs.query != first else second, limit=2 if inputs.limit == 1 else 1
        )
        repeat = await run(instance, site, other, outcome.plan, case=req["case"])
        if not repeat.results or repeat.plan != outcome.plan:
            raise Stop("REHEARSAL_FAILED")
        patch = {"from": plan.label, "to": outcome.plan.label, "method": outcome.method}
        await observe("repair_verified", 0)
    await jobs.finish(job, "completed", meter, result=outcome.results, patch=patch)


async def renew(jobs, job, action):
    while True:
        await asyncio.sleep(min(2, max(0.2, LEASE / 3)))
        try:
            await jobs.heartbeat(job)
        except Stop:
            action.cancel()
            return


async def fail(jobs, job, meter, code):
    if code == "STALE_LEASE":
        return
    state = "failed"
    if code in RETRY and job["attempt"] < MAX_ATTEMPTS and not meter.cloud:
        state = "queued"
    elif job["approved"]:
        state = "needs_review"
    await jobs.finish(job, state, meter, error=code)


async def handle(jobs, rid):
    job = await jobs.claim(rid)
    if not job:
        return
    beat = None
    meter = Usage()
    token = usage.set(meter)
    try:
        with span(rid, "worker") as parent:
            parent.set_attribute("attempt", job["attempt"])
            try:
                async with asyncio.timeout(150), browser() as instance:
                    with span(rid, "browser"):
                        action = asyncio.create_task(perform(jobs, job, instance, meter))
                        beat = asyncio.create_task(renew(jobs, job, action))
                        try:
                            await action
                        except asyncio.CancelledError:
                            if asyncio.current_task().cancelling():
                                raise
                            return
                return
            except (Stop, Error, TimeoutError) as exc:
                code = (
                    str(exc)
                    if isinstance(exc, Stop)
                    else "TIMEOUT"
                    if isinstance(exc, TimeoutError)
                    else "BROWSER_ERROR"
                )
            except Exception as exc:  # noqa: BLE001 - isolate unexpected errors at the worker boundary
                logger.error("trace=%s error=%s", rid, type(exc).__name__)
                code = "WORKER_ERROR"
            await fail(jobs, job, meter, code)
    finally:
        usage.reset(token)
        if beat:
            beat.cancel()
            with contextlib.suppress(asyncio.CancelledError, Stop):
                await beat


async def ensure_group(redis):
    try:
        await redis.xgroup_create(STREAM, GROUP, "0", mkstream=True)
    except ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise


async def publish_loop(jobs, redis):

    async def publish(rid):
        with span(rid, "enqueue"):
            await redis.xadd(STREAM, {"id": rid})

    sync_at = 0
    while True:
        clock = asyncio.get_running_loop().time()
        if clock >= sync_at:
            await scheduling.reconcile(jobs, redis)
            sync_at = clock + 3
        await scheduling.tick(jobs, redis)
        await jobs.dispatch(publish)
        await asyncio.sleep(0.35)


async def listen(jobs, redis):
    consumer = uuid.uuid4().hex
    recycle = int(os.getenv("DOMPROOF_RECYCLE_AFTER", "0"))
    processed = 0
    await ensure_group(redis)
    while True:
        pending = await redis.xautoclaim(STREAM, GROUP, consumer, LEASE * 1000, "0-0", count=1)
        messages = pending[1]
        if not messages:
            groups = await redis.xreadgroup(GROUP, consumer, {STREAM: ">"}, count=1, block=500)
            if not groups:
                continue
            messages = groups[0][1]
        for message, body in messages:
            rid = body["id"]
            with span(rid, "delivery"):
                await handle(jobs, rid)
            async with redis.pipeline() as pipe:
                await pipe.xack(STREAM, GROUP, message).xdel(STREAM, message).execute()

            processed += 1
            if recycle and processed >= recycle:
                logger.info("Recycling after %d deliveries", processed)
                return


async def main():
    jobs = Jobs()
    await jobs.init()
    async with redis_client() as redis:
        while True:
            try:
                async with asyncio.TaskGroup() as tasks:
                    publisher = tasks.create_task(publish_loop(jobs, redis))
                    await listen(jobs, redis)
                    publisher.cancel()
                return
            except* (RedisError, Stop) as exc:
                logger.warning("Worker reconnect: %s", type(exc).__name__)
                await asyncio.sleep(1)


if __name__ == "__main__":
    asyncio.run(main())
