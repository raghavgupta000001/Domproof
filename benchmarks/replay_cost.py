"""Opt-in paired public reads. Run with python -m benchmarks.replay_cost."""

import asyncio
import json
import os
from datetime import UTC, datetime
from time import monotonic

from domproof.browser import browser, run
from domproof.jobs import template
from domproof.models import local
from domproof.telemetry import Usage, usage
from domproof.workflow import Inputs, Stop, Workflow

CASES = [
    ("github", "task queues language:Python", "databases language:Rust"),
    ("pypi", "requests", "fastapi"),
    ("jobs", "latest", "intern"),
    ("rail", "12951", "12002"),
]


async def plan(site, query):
    base = template(site)
    choices = {s["op"]: s for s in base["steps"]}
    schema = {
        "type": "object",
        "properties": {
            "actions": {"type": "array", "items": {"type": "string", "enum": sorted(choices)}}
        },
        "required": ["actions"],
    }
    response = await local(
        "Plan this public lookup. Return actions in execution order, each once. Open the page first. If a textbox is available click it, fill and press enter. Verify the destination before extracting results.",
        {"website": site, "query": query, "available": sorted(choices)},
        schema,
    )
    base["steps"] = [choices[k] for k in response["actions"]]
    return Workflow.model_validate_json(json.dumps(base))


async def main():
    print(
        json.dumps(
            {
                "started": datetime.now(UTC).isoformat(),
                "model": os.getenv("DOMPROOF_MODEL", "qwen2.5:3b"),
            }
        ),
        flush=True,
    )
    async with browser() as instance:
        for site, a, b in CASES:
            saved = None
            for method, q in [
                ("teach", a),
                ("verify", b),
                ("plan", a),
                ("replay", a),
                ("replay", b),
                ("plan", b),
            ]:
                meter = Usage()
                context = usage.set(meter)
                start = monotonic()
                row = {"site": site, "query": q, "method": method}
                stop = False
                try:
                    workflow = await plan(site, q) if method == "plan" else saved
                    result = await run(instance, site, Inputs(query=q, limit=1), workflow)
                    if not result.results or (workflow and result.plan != workflow):
                        raise Stop("NO_VERIFIED_RESULT")
                    if method == "teach":
                        saved = result.plan
                    row["results"] = result.results
                except (Stop, ValueError, KeyError, TypeError) as exc:
                    row["error"] = str(exc) if isinstance(exc, Stop) else "INVALID_PLAN"
                    stop = method in ("teach", "verify") or row["error"] not in (
                        "INVALID_PLAN",
                        "NO_VERIFIED_RESULT",
                        "OLLAMA_UNAVAILABLE_OR_INVALID",
                    )
                finally:
                    usage.reset(context)
                row.update(
                    ms=round(1000 * (monotonic() - start)), calls=meter.calls, tokens=meter.tokens
                )
                print(json.dumps(row), flush=True)
                if stop:
                    break
                await asyncio.sleep(6)


if __name__ == "__main__":
    asyncio.run(main())
