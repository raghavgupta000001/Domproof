import json
from pathlib import Path

import pytest

from benchmarks.release import BUTTON
from benchmarks.score import score
from domproof import models, portal
from domproof.browser import browser
from domproof.workflow import Stop


def test_integrity():
    plan = portal.PROGRAM
    assert portal.compile_booking([list(step) for step in plan]) == plan
    for invalid in [plan[:-1], plan + (("commit", "booking"),), plan[::-1]]:
        with pytest.raises(Stop, match="INVALID_BOOKING_TRACE"):
            portal.compile_booking(invalid)


def test_score_requires_exact_coverage():
    file = Path(__file__).parents[1] / "docs/release/initial.jsonl"
    rows = [json.loads(line) for line in file.read_text().splitlines()]
    assert score(rows, 1)["gate"] is False
    with pytest.raises(ValueError):
        score(rows[:-1] + rows[:1], 1)


async def test_explicit_preview_contract(monkeypatch):
    async def no_choice(*args):
        return {"choice": "NONE"}

    monkeypatch.setattr(models, "local", no_choice)
    observed = []

    async def log(name, ms):
        observed.append(name)

    async with browser() as b:
        page = await b.new_page()
        changed = BUTTON.replace("Preview", "Inspect")
        await page.set_content(f"<form>{changed}</form>")
        box = await portal.target(page, "Preview", True, log)
        assert await box.inner_text() == "Inspect"
        assert observed == ["local_abstained", "verified_action_attribute"]
        for unsafe in [
            changed.replace("preview", "commit"),
            changed + changed.replace("Inspect", "Review"),
        ]:
            await page.set_content(f"<form>{unsafe}</form>")
            with pytest.raises(Stop, match="NO_SAFE_CANDIDATE"):
                await portal.target(page, "Preview", True, log)

        async def unsafe_choice(*args):
            return {"choice": "Finalize"}

        monkeypatch.setattr(models, "local", unsafe_choice)
        await page.set_content('<form><button data-action="commit">Finalize</button></form>')
        with pytest.raises(Stop, match="UNSAFE_EFFECT"):
            await portal.target(page, "Preview", True, log)
