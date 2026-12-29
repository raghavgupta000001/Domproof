"""Compare two supported selector strategies on unmodified public websites."""

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path

from domproof import board, pypi
from domproof.browser import browser, run
from domproof.jobs import template
from domproof.workflow import Inputs, Stop, Workflow


async def compare(site, query, alternate):
    plan = Workflow.model_validate_json(json.dumps(template(site)))
    row = {
        "site": site,
        "query": query,
        "started": datetime.now(UTC).isoformat(),
        "strategies": [plan.label, alternate],
        "matched": False,
    }
    async with browser() as instance:
        try:
            # Exercise both real paths directly without inducing a failure, altering the
            # document, saving a patch or enabling inference.
            inputs = Inputs(query=query, limit=2)
            normal = await run(instance, site, inputs, plan)
            row["primary"] = normal.results
            await asyncio.sleep(3)
            alternative = await run(instance, site, inputs, plan.relabel(alternate))
            row["alternate"] = alternative.results
            row["matched"] = bool(normal.results) and normal.results == alternative.results
        except Stop as exc:
            row["error"] = str(exc)
    row["finished"] = datetime.now(UTC).isoformat()
    return row


async def main():
    out = Path(".domproof/locators.json")
    out.parent.mkdir(exist_ok=True)
    rows = []
    for case in [("pypi", "requests", pypi.ALTERNATIVE), ("jobs", "latest", board.ALTERNATIVE)]:
        row = await compare(*case)
        rows.append(row)
        out.write_text(json.dumps(rows, indent=2) + "\n")
        print(row["site"], row["matched"], row.get("error"), flush=True)
    if not all(row["matched"] for row in rows):
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
