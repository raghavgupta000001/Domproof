import asyncio
import base64
import json
import os
import uuid
from datetime import timedelta

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from domproof import api, experiment, models, scheduling
from domproof.browser import browser, run
from domproof.jobs import Decision, Jobs, Request, now, one
from domproof.scaler import desired
from domproof.telemetry import Usage
from domproof.worker import handle
from domproof.workflow import Inputs, Stop

dbtest = pytest.mark.skipif(
    os.getenv("DOMPROOF_TEST_DB") != "1", reason="PostgreSQL and Redis opt-in"
)
ROOM = {"room": "Atlas Hall", "date": "2027-06-01", "time": "10:00", "seats": 2}


@pytest.fixture
async def jobs(registry):
    jobs = Jobs(registry)
    await jobs.init()
    await jobs.provision("test")
    return jobs


@dbtest
async def test_cancel_fences_worker_and_committed_effect(jobs):
    for committed in (False, True):
        rid = await jobs.enqueue("test", str(committed), Request(site="booking", booking=ROOM))
        await jobs.finish(await jobs.claim(rid), "awaiting_approval", Usage())
        row = (await jobs.runs("test", rid))[0]
        await jobs.decide(
            "test", rid, Decision(approve=True, booking=ROOM, token=row["token"], version=1)
        )
        job = await jobs.claim(rid)
        with pytest.raises(Stop, match="NOT_FOUND"):
            await jobs.cancel("other", rid)
        if committed:
            await jobs.submit(job, ROOM)
            with pytest.raises(Stop, match="TOO_LATE"):
                await jobs.cancel("test", rid)
        else:
            await jobs.cancel("test", rid)
            await jobs.cancel("test", rid)
            with pytest.raises(Stop, match="STALE_LEASE"):
                await jobs.submit(job, ROOM)
            with pytest.raises(Stop, match="STALE_LEASE"):
                await jobs.finish(job, "completed", Usage())
            await handle(jobs, rid)
            assert (await jobs.runs("test", rid))[0]["state"] == "cancelled"


@dbtest
async def test_mcp_scope_and_revocation(jobs, monkeypatch):
    monkeypatch.setattr(api, "jobs", jobs)
    with TestClient(api.app) as dashboard, TestClient(api.app) as client:
        dashboard.get("/api/session")
        token = dashboard.post("/api/client/issue").json()["token"]
        client.headers.update({"Authorization": "Bearer " + token, "Idempotency-Key": "bridge"})
        assert (
            client.post(
                "/api/mcp/runs", json={"site": "lab", "query": "abc", "repair": True}
            ).status_code
            == 409
        )
        data = {"site": "booking", "booking": ROOM}
        rid = client.post("/api/mcp/runs", json=data).raise_for_status().json()["id"]
        assert client.post("/api/mcp/runs", json=data).json()["id"] == rid
        await handle(jobs, rid)
        path = "/api/mcp/runs/" + rid
        row = client.get(path).json()
        assert row["state"] == "awaiting_approval" and "token" not in row
        detail = dashboard.get("/api/runs/" + rid).json()
        proof = {"approve": True, "booking": ROOM, "version": 1, "token": detail["token"]}
        assert client.post("/api/runs/" + rid + "/decision", json=proof).status_code == 401
        client.get("/api/session")
        assert client.post("/api/runs/" + rid + "/decision", json=proof).status_code == 404
        dashboard.post("/api/runs/" + rid + "/cancel").raise_for_status()
        assert dashboard.post("/api/runs/" + rid + "/decision", json=proof).status_code == 409
        assert client.get(path).json()["state"] == "cancelled"
        dashboard.post("/api/client/revoke").raise_for_status()
        assert client.get(path).status_code == 401
        async with jobs.db() as db:
            assert not await one(db, "SELECT 1 FROM dp_receipts")


@dbtest
@pytest.mark.parametrize("every", [None, 60])
async def test_schedule_recovery_and_coalescing(jobs, monkeypatch, every):
    monkeypatch.setattr(scheduling, "DUE", "test:" + uuid.uuid4().hex)
    owner = uuid.uuid4().hex
    await jobs.provision(owner)
    spec = scheduling.Schedule(
        request=Request(site="timetable"),
        start_at=(now() + timedelta(minutes=1)).isoformat(),
        every_minutes=every,
    )
    sid = await scheduling.create(jobs, owner, "k", spec)
    assert sid == await scheduling.create(jobs, owner, "k", spec)
    with pytest.raises(Stop, match="NOT_FOUND"):
        await scheduling.cancel(jobs, "other", sid)
    async with scheduling.redis_client() as redis:
        try:
            await scheduling.fire(jobs, redis, sid)
            assert not await jobs.runs(owner)
            async with jobs.db() as db:
                await db.execute("UPDATE dp_schedules SET next_at=now()-interval '130 minutes'")
            await scheduling.reconcile(jobs, redis)
            await asyncio.gather(scheduling.tick(jobs, redis), scheduling.tick(jobs, redis))
            rows = await scheduling.upcoming(jobs, owner)
            assert bool(rows) == bool(every)
            if every:
                assert rows[0]["next_at"] > now()
                await scheduling.cancel(jobs, owner, sid)
            await redis.zadd(scheduling.DUE, {sid: 0})
            await scheduling.tick(jobs, redis)
            assert not await redis.zcard(scheduling.DUE)
            assert len(await jobs.runs(owner)) == 1
        finally:
            await redis.delete(scheduling.DUE, "dp:bucket:" + owner)


@dbtest
async def test_bucket_atomic():
    owner = uuid.uuid4().hex
    async with scheduling.redis_client() as redis:
        accepted = await asyncio.gather(*(scheduling.admit(redis, owner, 2) for _ in range(10)))
        assert sum(accepted) == 2
        await redis.delete("dp:bucket:" + owner)


def test_schedule_validation_and_scaling():
    with pytest.raises(ValidationError):
        scheduling.Schedule(
            request=Request(site="booking", booking=ROOM), start_at=now().isoformat()
        )
    with pytest.raises(ValidationError):
        scheduling.Schedule(request=Request(site="lab", query="test"), start_at="2029-01-01")
    assert desired(90, 1, 0, 2, 3) == 2
    assert desired(1, 2, 0, 2, 3) == 2
    assert desired(0, 2, 15, 2, 3) == 1


async def test_numbered_synthetic_input_and_accounting(monkeypatch):
    seen = []

    async def post(self, url, *, headers, json):
        parts = json["contents"][0]["parts"]
        seen.append(parts)
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"candidates": [{"content": {"parts": [{"text": '{"choice": 1}'}]}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    for k, v in {
        "GEMINI_API_KEY": "fake",
        "DOMPROOF_GEMINI_MODEL": "gemini-fake",
        "DOMPROOF_CLOUD_BUDGET_USD": "0.02",
        "DOMPROOF_GEMINI_CALL_CEILING_USD": "0.01",
    }.items():
        monkeypatch.setenv(k, v)
    budget = experiment.Budget()
    async with browser() as b:
        q = Inputs(query="never send my topic")
        plan = (await run(b, "lab", q)).plan
        for case, tier, code in [
            ("dom_a", "dom", "PROPOSAL_REJECTED"),
            ("visual_a", "vision", None),
            ("dom_b", "dom", "BUDGET_EXHAUSTED"),
        ]:
            mode = experiment.Proposal(case, tier, budget)
            if code:
                with pytest.raises(Stop, match=code):
                    await run(b, "lab", q, plan, case=case, mode=mode)
            else:
                out = await run(b, "lab", q, plan, case=case, mode=mode)
                assert out.method == "vision" and out.results
        assert not b.contexts
    assert len(seen) == budget.calls == 2 and q.query not in json.dumps(seen)
    assert "action=" not in str(seen[0]) and "software repositories" in seen[0][0]["text"]
    assert base64.b64decode(seen[1][1]["inlineData"]["data"]).startswith(b"\x89PNG")


async def test_accounted_fallback(monkeypatch):
    async def abstain(*args):
        return {"choice": -1}

    async def gemini(parts, reserve):
        reserve()
        return {"choice": 1 if len(parts) == 2 else -1}

    monkeypatch.setattr(experiment, "CASES", ["visual_a", "duplicate", "challenge"])
    monkeypatch.setattr(models, "local", abstain)
    monkeypatch.setattr(models, "generate", gemini)
    monkeypatch.setenv("DOMPROOF_CLOUD_BUDGET_USD", "0.02")
    monkeypatch.setenv("DOMPROOF_GEMINI_CALL_CEILING_USD", "0.01")
    async with browser() as b:
        report = await experiment.evaluate(b, True)
    assert report["calls"] == 2
    assert [r["attempts"][-1]["outcome"] for r in report["cases"]] == [
        "verified",
        "AMBIGUOUS_CONTROL",
        "ACCESS_CHALLENGE",
    ]


async def test_ollama_vision_without_cloud(monkeypatch):
    seen = []

    async def post(self, url, *, json):
        assert url == "http://127.0.0.1:11434/api/chat"
        image = json["messages"][1].get("images")
        seen.append(json["model"])
        if image:
            assert base64.b64decode(image[0]).startswith(b"\x89PNG")
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"message": {"content": '{"choice": 1}' if image else '{"choice":-1}'}},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    monkeypatch.setenv("DOMPROOF_MODEL", "qwen2.5:3b")
    monkeypatch.setenv("DOMPROOF_OLLAMA_HOST", "127.0.0.1")
    monkeypatch.setattr(experiment, "CASES", ["visual_a"])
    async with browser() as b:
        result = await experiment.evaluate(b, False, "gemma3:4b")
    assert seen == ["qwen2.5:3b", "qwen2.5:3b", "gemma3:4b"]
    assert result["calls"] == 0 and result["cases"][0]["attempts"][-1]["outcome"] == "verified"
