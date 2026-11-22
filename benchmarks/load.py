"""Burst of synthetic searches through real stream consumers, in an isolated schema."""

import asyncio
import json
import math
import time
import uuid
from pathlib import Path

import psutil
from psycopg import sql
from psycopg.conninfo import make_conninfo

from domproof import worker
from domproof.jobs import Jobs, Request
from domproof.store import Registry


async def trial(jobs, redis, n, size=12):
    owner = uuid.uuid4().hex
    await jobs.provision(owner)
    worker.STREAM = "dp:bench:" + owner
    process = psutil.Process()
    peak = 0

    async def sample():
        nonlocal peak
        while True:
            rss = 0
            for p in [process, *process.children(recursive=True)]:
                try:
                    rss += p.memory_info().rss
                except psutil.NoSuchProcess:
                    pass
            peak = max(peak, rss)
            await asyncio.sleep(0.08)

    async def publish(rid):
        await redis.xadd(worker.STREAM, {"id": rid})

    start = time.monotonic()
    for i in range(size):
        await jobs.enqueue(owner, str(i), Request(site="lab", query=f"project {i}", limit=1))
    tasks = [asyncio.create_task(worker.listen(jobs, redis)) for _ in range(n)]
    tasks.append(asyncio.create_task(sample()))
    try:
        async with asyncio.timeout(120):
            while True:
                for task in tasks:
                    if task.done():
                        task.result()
                await jobs.dispatch(publish)
                rows = await jobs.runs(owner)
                if all(r["finished"] for r in rows) and not await redis.xlen(worker.STREAM):
                    break
                await asyncio.sleep(0.12)
        elapsed = time.monotonic() - start
        waits = sorted(round((r["started"] - r["created"]).total_seconds() * 1000) for r in rows)
        correct = sum(
            r["attempt"] == 1
            and r["state"] == "completed"
            and r["result"]
            == [{"name": "sample/repo-1", "url": "https://search.invalid/sample/repo-1"}]
            for r in rows
        )
        if correct != size:
            raise RuntimeError("Unexpected outcomes")
        return {
            "contexts": n,
            "correct": correct,
            "seconds": round(elapsed, 2),
            "jobs_per_second": round(size / elapsed, 2),
            "queue_ms_p50": waits[math.ceil(0.5 * size) - 1],
            "queue_ms_p95": waits[math.ceil(0.95 * size) - 1],
            "peak_tree_rss_mib": round(peak / 2**20),
        }
    finally:
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await redis.delete(worker.STREAM)


async def main():
    root = Registry()
    schema = "dp_load_" + uuid.uuid4().hex
    async with await root.connect() as db:
        await db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    try:
        jobs = Jobs(Registry(make_conninfo(root.dsn, options="-csearch_path=" + schema)))
        await jobs.init()
        async with worker.redis_client() as redis:
            stats = [await trial(jobs, redis, n) for n in (1, 2, 4)]
        Path(".domproof").mkdir(exist_ok=True)
        Path(".domproof/load.json").write_text(json.dumps(stats, indent=2) + "\n")
        print(stats)
    finally:
        async with await root.connect() as db:
            await db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))


if __name__ == "__main__":
    asyncio.run(main())
