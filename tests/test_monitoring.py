"""Regression checks. These fixtures never contribute to the published live report."""

import asyncio
import json
import os
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from domproof import api, board, insights, models, pypi, scheduling
from domproof.browser import browser, choose
from domproof.jobs import Jobs, Request
from domproof.telemetry import Usage
from domproof.workflow import Stop

dbtest = pytest.mark.skipif(os.getenv("DOMPROOF_TEST_DB") != "1", reason="PostgreSQL opt in")


@pytest.fixture
async def jobs(registry):
    j = Jobs(registry)
    await j.init()
    await j.provision("me")
    await j.provision("them")
    return j


@pytest.mark.parametrize(
    "text,term", [("Find Python jobs for intern", "intern"), ("Show latest Python jobs", "latest")]
)
async def test_board_prompt(text, term):
    assert models.intent_site(text) == "jobs"
    site, inputs = await models.route_request(text, "jobs")
    assert site == "jobs" and inputs.query == term


async def test_board_checks_links_and_recovers_missing_class():
    async with browser() as b:
        page = await b.new_page()

        def title(n, text):
            return f'<li><h2><a href="/jobs/{n}/">{text}</a></h2></li>'

        content = (
            '<title>Python Job Board</title><main><ol class="list-recent-jobs">'
            + title(1, "Internship")
            + title(2, "Internet Engineer")
            + "</ol></main>"
        )
        await page.route("**/*", lambda r: r.fulfill(body=content, content_type="text/html"))
        await page.goto(board.search_url("latest"))
        with pytest.raises(Stop, match="SELECTOR_DRIFT"):
            await board.listings(page, "intern", board.LABEL, False)
        label, items = await board.listings(page, "intern", board.LABEL, True)
        assert label == board.ALTERNATIVE and items == [
            {"name": "Internship", "url": board.ORIGIN + "/jobs/1/"}
        ]
        assert len((await board.listings(page, "latest", label, False))[1]) == 2
        for bad in [
            content.replace("/jobs/1/", "https://example.org/jobs/1/"),
            content.replace("</h2>", '<a href="/jobs/12/">Another</a></h2>'),
        ]:
            await page.set_content(bad)
            with pytest.raises(Stop, match="AMBIGUOUS_CONTROL"):
                await board.listings(page, "latest", label, True)


async def test_package_identity_required_for_recovery():
    async with browser() as b:
        page = await b.new_page()
        await page.route(
            "**/*",
            lambda r: r.fulfill(
                body="<main><h1>Requests 1.2</h1></main>", content_type="text/html"
            ),
        )
        await page.goto(pypi.search_url("requests"))
        with pytest.raises(Stop, match="SELECTOR_DRIFT"):
            await pypi.identify(page, "requests", pypi.LABEL, False)
        label, results = await pypi.identify(page, "requests", pypi.LABEL, True)
        assert label == pypi.ALTERNATIVE and results[0]["name"] == "Requests 1.2"
        assert (await pypi.identify(page, "requests", label, False))[1] == results
        await page.set_content(
            "<header><h1>Requests 1.2</h1></header><main><h1>Project details</h1></main>"
        )
        assert (await pypi.identify(page, "requests", label, False))[1] == results
        await page.set_content("<main><h1>wrong 1.2</h1></main>")
        with pytest.raises(Stop, match="PACKAGE_MISMATCH"):
            await pypi.identify(page, "requests", label, True)
        await page.set_content("<main><h1>requests 1.2</h1><h1>requests 2.0</h1></main>")
        with pytest.raises(Stop, match="AMBIGUOUS_CONTROL"):
            await pypi.identify(page, "requests", label, True)


def test_cloud_consent_is_scoped():
    for site, repair in [("pypi", True), ("jobs", True), ("lab", True), ("github", False)]:
        with pytest.raises(ValidationError):
            Request(site=site, query="queues", repair=repair, cloud=True)
    allowed = Request(site="github", query="queues", repair=True, cloud=True)
    with pytest.raises(ValidationError):
        scheduling.Schedule(request=allowed, start_at="2030-01-01T12:00:00Z")


async def test_cloud_fallback_scrubs_and_limits_choices(monkeypatch):
    calls = []

    async def reserve(ceiling, budget):
        calls.append((ceiling, budget))

    async def refuse(labels):
        raise Stop("NO_SAFE_CANDIDATE")

    async def post(self, url, *, headers, json):
        calls.append(json)
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"candidates": [{"content": {"parts": [{"text": '{"choice":1}'}]}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    monkeypatch.setattr(models, "suggest", refuse)
    for key, value in {
        "GEMINI_API_KEY": "test",
        "DOMPROOF_GEMINI_MODEL": "gemini-test",
        "DOMPROOF_GEMINI_CALL_CEILING_USD": "0.01",
        "DOMPROOF_CLOUD_BUDGET_USD": "0.01",
    }.items():
        monkeypatch.setenv(key, value)
    async with browser() as b:
        page = await b.new_page()
        await page.set_content(
            '<main><input aria-label="Find users"><input aria-label="Search repositories Confidential"></main>'
        )
        with pytest.raises(Stop, match="NO_SAFE_CANDIDATE"):
            await choose(page, "old", "local")
        assert not calls
        assert await choose(page, "old", "local", reserve) == (
            "Search repositories Confidential",
            "gemini",
        )
        assert len(calls) == 2 and "Confidential" not in json.dumps(calls[1])
        with pytest.raises(Stop, match="NO_SAFE_CANDIDATE"):
            await models.cloud_choice(["Search repos", "Search projects"], reserve)
        assert len(calls) == 2


@dbtest
async def test_budget_survives_retries_and_is_shared(jobs):
    req = Request(site="github", query="example", repair=True, cloud=True)
    first, second = [
        await jobs.claim(await jobs.enqueue(user, "run", req)) for user in ("me", "them")
    ]

    async def claim(job):
        await jobs.reserve_cloud(job, Decimal("0.01"), Decimal("0.01"))

    results = await asyncio.gather(claim(first), claim(second), return_exceptions=True)
    assert sorted(map(str, results)) == ["BUDGET_EXHAUSTED", "None"]
    winner = [first, second][results.index(None)]
    with pytest.raises(Stop, match="CLOUD_NOT_ALLOWED"):
        await claim(winner)
    row = (await jobs.runs(winner["owner"], winner["id"]))[0]
    assert row["cloud_calls"] == 1 and row["cloud_cost_usd"] is None
    assert row["cloud_reserved_usd"] == 0.01
    assert await insights.stats(jobs, None)


@dbtest
async def test_changes_are_isolated_and_ignore_reordering_and_failed_reads(jobs):
    a = {"name": "a", "url": "https://www.python.org/jobs/1/"}
    b = {"name": "b", "url": "https://www.python.org/jobs/2/"}

    async def finish(key, items, who="me", limit=3):
        rid = await jobs.enqueue(who, key, Request(site="jobs", query="latest", limit=limit))
        await jobs.finish(
            await jobs.claim(rid), "failed" if items is None else "completed", Usage(), result=items
        )
        return rid

    await finish("one", [a, b])
    before = await finish("two", [b, a])
    await finish("fail", None)
    await finish("other", [], "them")
    await finish("limit", [a], limit=1)
    after = await finish("changed", [b])
    report = await insights.report(jobs, "me")
    assert len(report["changes"]) == 1
    change = report["changes"][0]
    assert change["removed"] == [a] and not change["added"]
    assert (change["id"], change["prior_id"]) == (after, before)
    assert report["sites"][0]["failed"] == 1 and report["sites"][0]["completed"] == 4
    assert not (await insights.report(jobs, "them"))["changes"]
    text = insights.prometheus(report["sites"])
    assert (
        'domproof_completed{site="jobs"} 4' in text and "latest" not in text and after not in text
    )


@dbtest
async def test_metrics_access_and_workspace_authorization(jobs, monkeypatch):
    monkeypatch.setattr(api, "jobs", jobs)
    monkeypatch.delenv("DOMPROOF_METRICS_FILE", raising=False)
    monkeypatch.delenv("DOMPROOF_METRICS_TOKEN", raising=False)
    with TestClient(api.app) as client:
        assert client.get("/metrics").status_code == 404
        assert client.get("/api/insights").status_code == 401
        monkeypatch.setenv("DOMPROOF_METRICS_TOKEN", "f" * 48)
        assert client.get("/metrics").status_code == 404
        assert (
            client.get("/metrics", headers={"Authorization": "Bearer " + "f" * 48}).status_code
            == 200
        )
        client.get("/api/session")
        assert client.get("/api/insights").json() == {"sites": [], "changes": [], "days": 14}


async def test_search_role_and_accessible_label_changes(monkeypatch):
    async def pick(labels):
        assert labels == ["Find repositories"]
        return 0

    monkeypatch.setattr(models, "suggest", pick)
    async with browser() as b:
        page = await b.new_page()
        await page.set_content(
            '<main><span id="name">Find repositories</span><input aria-labelledby="name" type="search"></main>'
        )
        assert await choose(page, "Old label", "local") == ("Find repositories", "local")
        assert await choose(page, "Find repositories", "off") == ("Find repositories", "exact")
        await page.set_content(
            '<main><input type="search" aria-label="Search GitHub"><input aria-label="Search GitHub"></main>'
        )
        with pytest.raises(Stop, match="AMBIGUOUS_CONTROL"):
            await choose(page, "Search GitHub", "local")


async def test_confirmation_requires_a_known_field_and_explicit_consent(monkeypatch):
    seen = []

    async def reserve(ceiling, budget):
        seen.append((ceiling, budget))

    async def choose_first(labels, callback):
        assert labels == ["Search GitHub", "Find people"]
        await callback(1, 2)
        return 0

    monkeypatch.setattr(models, "cloud_choice", choose_first)
    async with browser() as b:
        page = await b.new_page()
        await page.set_content(
            '<main><input aria-label="Search GitHub"><input aria-label="Find people"></main>'
        )
        assert await choose(page, "Search GitHub", "local", reserve) == ("Search GitHub", "exact")
        with pytest.raises(Stop, match="FIELD_CONFIRMATION_UNAVAILABLE"):
            await choose(page, "Search GitHub", "confirm")
        assert not seen
        assert await choose(page, "Search GitHub", "confirm", reserve) == (
            "Search GitHub",
            "gemini_confirmed",
        )
        assert seen == [(1, 2)]
        await page.set_content('<main><input aria-label="Search elsewhere"></main>')
        with pytest.raises(Stop, match="FIELD_CONFIRMATION_UNAVAILABLE"):
            await choose(page, "Search GitHub", "confirm", reserve)
        assert seen == [(1, 2)]


def test_confirmation_cannot_be_scheduled_or_inferred():
    req = Request(site="github", query="public", repair=True, cloud="confirm")
    with pytest.raises(ValidationError):
        scheduling.Schedule(request=req, start_at="2030-01-01T12:00:00Z")
    for changes in ({"site": "lab"}, {"natural": True}, {"repair": False}, {"cloud": "enabled"}):
        with pytest.raises(ValidationError):
            Request.model_validate({**req.model_dump(), **changes})


@dbtest
async def test_cloud_statistics_saved_without_raw_provider_response(jobs, monkeypatch):
    from domproof.telemetry import usage

    async def post(self, url, *, headers, json):
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "usageMetadata": {
                    "promptTokenCount": 10,
                    "candidatesTokenCount": 3,
                    "totalTokenCount": 13,
                    "private": "omit",
                },
                "candidates": [
                    {"finishReason": "STOP", "content": {"parts": [{"text": '{"choice":0}'}]}}
                ],
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setenv("DOMPROOF_GEMINI_MODEL", "gemini-test")
    req = Request(site="github", query="public", repair=True, cloud="confirm")
    rid = await jobs.enqueue("me", "confirm", req)
    job = await jobs.claim(rid)
    await jobs.reserve_cloud(job, Decimal("0.01"), Decimal("0.01"))
    meter = Usage()
    token = usage.set(meter)
    try:
        assert await models.generate([{"text": "public"}], lambda: None) == {"choice": 0}
    finally:
        usage.reset(token)
    await jobs.finish(job, "completed", meter)
    row = (await jobs.runs("me", rid))[0]
    stats = row["cloud_usage"]
    assert (
        stats["totalTokenCount"] == 13 and stats["elapsed_ms"] >= 0 and stats["http_status"] == 200
    )
    assert row["cloud_cost_usd"] is None and "private" not in stats and "candidates" not in stats


async def test_gemini_timeout_is_not_retried(monkeypatch):
    from domproof.telemetry import usage
    from domproof.worker import fail

    results = []

    async def post(self, url, *, headers, json):
        assert json["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "MINIMAL"}
        results.append("post")
        raise httpx.ReadTimeout("timed out")

    class Recorder:
        async def finish(self, job, state, meter, *, error):
            results.append((state, error))

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    monkeypatch.setenv("DOMPROOF_GEMINI_MODEL", "gemini-helium")
    meter = Usage()
    token = usage.set(meter)
    try:
        with pytest.raises(Stop, match="CLOUD_TIMEOUT"):
            await models.generate([{"text": "public"}], lambda: None)
        assert meter.cloud["elapsed_ms"] >= 0
        await fail(Recorder(), {"attempt": 1, "approved": False}, meter, "TIMEOUT")
    finally:
        usage.reset(token)
    assert results == ["post", ("failed", "TIMEOUT")]
