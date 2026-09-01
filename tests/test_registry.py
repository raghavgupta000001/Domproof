import asyncio
import os

import psycopg
import pytest

from domproof.workflow import SPEC, Event, Inputs, Stop, compile_trace

pytestmark = pytest.mark.skipif(
    os.getenv("DOMPROOF_TEST_DB") != "1",
    reason="Set DOMPROOF_TEST_DB=1 for isolated PostgreSQL tests",
)


async def test_registry_concurrent_publish_and_rollback(registry):
    inputs = Inputs(query="one")
    slots = {"$query": inputs.query, "$limit": inputs.limit}
    plan = compile_trace(
        "lab", "Original", inputs, [Event(op, slots.get(v, v), 0) for op, v in SPEC]
    )
    assert await registry.publish(plan, 0, "initial") == 1
    outcomes = await asyncio.gather(
        *[registry.publish(plan.relabel(label), 1, "repair") for label in ["A", "B"]],
        return_exceptions=True,
    )
    assert 2 in outcomes and any(
        isinstance(e, Stop) and str(e) == "STALE_VERSION" for e in outcomes
    )
    assert (await registry.load("lab", 1)).workflow == plan
    assert await registry.rollback("lab", 1) == 3
    assert (await registry.load("lab")).workflow == plan
    with pytest.raises(psycopg.errors.RaiseException):
        async with await registry.connect() as db:
            await db.execute("UPDATE domproof_versions SET reason='rewritten'")
    assert len(await registry.history("lab")) == 3


async def test_no_publish_on_failure(registry):
    from domproof.cli import execute, parser

    def args(*words):
        return parser().parse_args([*words, "--site", "lab"])

    await execute(args("teach", "initial"), registry)
    for case in ["503", "challenge", "duplicate"]:
        with pytest.raises(Stop):
            await execute(args("replay", "next", "--case", case), registry)
    with pytest.raises(Stop, match="LABEL_APPROVAL_MISMATCH"):
        await execute(
            args("replay", "next", "--case", "alias", "--accept-label", "stale"), registry
        )
    assert len(await registry.history("lab")) == 1
