"""Opt-in live smoke check. Uses the current saved version and six public queries."""

import asyncio
import json

from domproof.browser import browser, run
from domproof.store import Registry
from domproof.workflow import Inputs


async def check():
    revision = await Registry().load("github")
    queries = [
        "task queues language:Python",
        "databases language:Rust",
        "computer vision",
        "networking language:Go",
        "compilers language:Java",
        "zzdomproofempty123456unique99",
    ]
    reports = []
    async with browser() as instance:
        for i, query in enumerate(queries):
            if i:
                await asyncio.sleep(6)
            limit = i % 5 + 1
            result = await run(
                instance, "github", Inputs(query=query, limit=limit), revision.workflow
            )
            assert result.method == "exact"
            assert len(result.results) == (limit if i < 5 else 0)
            reports.append(
                {
                    "query": query,
                    "version": revision.version,
                    "limit": limit,
                    "results": result.results,
                    "method": result.method,
                }
            )
    print(json.dumps(reports, indent=2))


if __name__ == "__main__":
    asyncio.run(check())
