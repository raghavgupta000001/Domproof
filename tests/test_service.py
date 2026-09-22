import asyncio
import os

import pytest
from fastapi.testclient import TestClient

from domproof import api, pypi, wiki
from domproof.jobs import Change, Decision, Jobs, Request, one
from domproof.models import route_request
from domproof.telemetry import Usage
from domproof.worker import handle
from domproof.workflow import Stop


@pytest.mark.parametrize(
    "text,site,topic",
    [
        ("Search Wikipedia for London", "wikipedia", "London"),
        ("Show turtles on Wikipedia", "wikipedia", "turtles"),
        ("Look up fastapi on PyPI", "pypi", "fastapi"),
    ],
)
async def test_intent(text, site, topic):
    actual, args = await route_request(text)
    assert actual == site and args.query == topic


async def test_ambiguous_and_wrong_inputs():
    for text in ["Delete a file", "Show GitHub projects on Wikipedia", "Buy a phone on PyPI"]:
        with pytest.raises(Stop):
            await route_request(text)
    with pytest.raises(Stop):
        pypi.search_url("../a")
    assert pypi.search_url("Async_IO") == "https://pypi.org/project/async-io/"
    assert "search=C%2B%2B" in wiki.search_url("C++")


dbtest = pytest.mark.skipif(os.getenv("DOMPROOF_TEST_DB") != "1", reason="PostgreSQL opt-in")
USER = "a" * 64
OTHER = "b" * 64
ROOM = {"room": "Atlas Hall", "seats": 12, "time": "15:00", "date": "2027-02-01"}


@pytest.fixture
async def jobs(registry):
    j = Jobs(registry)
    await j.init()
    await j.provision(USER)
    await j.provision(OTHER)
    return j


@dbtest
async def test_fencing_and_recovery(jobs):
    inp = Request(site="timetable")
    a, b = await asyncio.gather(*[jobs.enqueue(USER, "unique", inp) for _ in range(2)])
    assert a == b
    with pytest.raises(Stop, match="IDEMPOTENCY_CONFLICT"):
        await jobs.enqueue(USER, "unique", Request(site="lab", query="another"))

    async def unavailable(_):
        raise ConnectionError()

    with pytest.raises(ConnectionError):
        await jobs.dispatch(unavailable)
    received = []

    async def send(value):
        received.append(value)

    await jobs.dispatch(send)
    assert received == [a]
    old = await jobs.claim(a)
    assert not await jobs.claim(a)
    async with jobs.db() as db:
        await db.execute("UPDATE dp_runs SET lease_until=now() WHERE id=%s", (a,))
    current = await jobs.claim(a)
    with pytest.raises(Stop, match="STALE_LEASE"):
        await jobs.finish(old, "failed", Usage())
    await jobs.finish(current, "completed", Usage())
    assert (await jobs.runs(USER, a))[0]["state"] == "completed"


@dbtest
async def test_approval_binding_and_receipt_reconciliation(jobs):
    rid = await jobs.enqueue(USER, "book", Request(site="booking", booking=ROOM))
    await handle(jobs, rid)
    row = (await jobs.runs(USER, rid))[0]
    assert row["state"] == "awaiting_approval"
    decision = Decision(approve=True, booking=ROOM, token=row["token"], version=1)
    with pytest.raises(Stop, match="NOT_FOUND"):
        await jobs.decide(OTHER, rid, decision)
    for change in [{"version": 2}, {"token": "wrong"}, {"booking": {**ROOM, "seats": 23}}]:
        with pytest.raises(Stop, match="CHANGED_APPROVAL"):
            await jobs.decide(USER, rid, Decision(**{**decision.model_dump(), **change}))
    await jobs.decide(USER, rid, decision)
    with pytest.raises(Stop, match="STALE_APPROVAL"):
        await jobs.decide(USER, rid, decision)
    original = await jobs.claim(rid)
    receipt = await jobs.submit(original, ROOM)
    # Simulate loss of the worker after committing a receipt but before ack.
    async with jobs.db() as db:
        await db.execute("UPDATE dp_runs SET lease_until=now() WHERE id=%s", (rid,))
    await handle(jobs, rid)
    row = (await jobs.runs(USER, rid))[0]
    assert row["state"] == "completed" and receipt in row["result"][0]["name"]
    async with jobs.db() as db:
        assert (await one(db, "SELECT count(*) AS n FROM dp_receipts"))["n"] == 1


@dbtest
async def test_expired_and_denied(jobs):
    for action in ("expired", "denied"):
        rid = await jobs.enqueue(USER, action, Request(site="booking", booking=ROOM))
        await jobs.finish(await jobs.claim(rid), "awaiting_approval", Usage())
        row = (await jobs.runs(USER, rid))[0]
        decision = Decision(approve=False, booking=ROOM, token=row["token"], version=1)
        if action == "expired":
            async with jobs.db() as db:
                await db.execute("UPDATE dp_runs SET expires=now()")
            with pytest.raises(Stop, match="STALE_APPROVAL"):
                await jobs.decide(USER, rid, decision)
            await jobs.dispatch(None)
        else:
            await jobs.decide(USER, rid, decision)
        assert (await jobs.runs(USER, rid))[0]["state"] == action
    async with jobs.db() as db:
        assert (await one(db, "SELECT count(*) AS n FROM dp_receipts"))["n"] == 0


@dbtest
async def test_pinned_patch_and_rollback(jobs):
    request = Request(site="lab", query="check", case="alias")
    pending = await jobs.enqueue(USER, "pending", request)
    rid = await jobs.enqueue(USER, "repair", request)
    await handle(jobs, rid)
    assert await jobs.change(USER, "lab", Change(parent=1, run_id=rid)) == 2
    with pytest.raises(Stop, match="STALE_VERSION"):
        await jobs.change(USER, "lab", Change(parent=1, run_id=rid))
    with pytest.raises(Stop, match="UNVERIFIED_PATCH"):
        await jobs.change(OTHER, "lab", Change(parent=1, run_id=rid))
    assert (await jobs.claim(pending))["version"] == 1
    assert await jobs.change(USER, "lab", Change(parent=2, version=1)) == 3


@dbtest
async def test_private_sessions_and_socket_cursor(jobs, monkeypatch):
    monkeypatch.setattr(api, "jobs", jobs)
    with TestClient(api.app) as first, TestClient(api.app) as second:
        for client in [first, second]:
            client.get("/api/session").raise_for_status()
        first.post(
            "/api/runs", headers={"Idempotency-Key": "1"}, json={"site": "timetable"}
        ).raise_for_status()
        rid = first.get("/api/runs").json()[0]["id"]
        assert second.get("/api/runs/" + rid).status_code == 404
        assert second.get("/api/runs").json() == []
        with first.websocket_connect("/api/runs/" + rid + "/events") as ws:
            cursor = ws.receive_json()["events"][-1]["seq"]
        await handle(jobs, rid)
        with first.websocket_connect(f"/api/runs/{rid}/events?after={cursor}") as ws:
            msg = ws.receive_json()
            assert msg["run"]["state"] == "completed"
            assert msg["events"][-1]["name"] == "completed" and all(
                e["seq"] > cursor for e in msg["events"]
            )
