"""Run explicitly with a local Ollama service. No browser or cloud access."""

import asyncio
import json
from pathlib import Path

from domproof.models import route
from domproof.workflow import Stop


async def check():
    rows = json.loads(Path(__file__).with_name("prompts.json").read_text())
    report = []
    for prompt, query, limit in rows:
        try:
            result = await route(prompt)
            actual = result.model_dump()
            ok = (result.query.lower(), result.limit) == (str(query).lower(), limit)
        except Stop as e:
            actual = str(e)
            ok = query is None and actual in {
                "CLARIFY_REQUEST",
                "NEED_TOPIC",
                "UNSUPPORTED_REQUEST",
            }
        report.append({"prompt": prompt, "expected": query, "actual": actual, "passed": ok})
        print(report[-1], flush=True)
    Path("docs/replay/routing.json").write_text(json.dumps(report, indent=2) + "\n")
    assert sum(r["passed"] for r in report[:10]) >= 9 and all(r["passed"] for r in report[10:])


if __name__ == "__main__":
    asyncio.run(check())
