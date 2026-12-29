import json
import os
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from domproof import insights, worker
from domproof.jobs import Change, Jobs, Request, template
from domproof.scheduling import Schedule
from domproof.telemetry import Usage
from domproof.workflow import Stop, Workflow


def test_teaching_is_single_typed_public_run():
    for options in [
        {"site": "lab"},
        {"site": "github", "repair": True},
        {"site": "github", "natural": True},
    ]:
        with pytest.raises(ValidationError):
            Request(query="task queues", teach=True, **options)
    with pytest.raises(ValidationError):
        Schedule(
            request=Request(site="github", query="task queues", teach=True),
            start_at="2030-01-01T00:00:00Z",
        )


@pytest.mark.skipif(os.getenv("DOMPROOF_TEST_DB") != "1", reason="PostgreSQL opt in")
@pytest.mark.parametrize("successful", [True, False])
async def test_teach_then_review(registry, monkeypatch, successful):
    jobs = Jobs(registry)
    await jobs.init()
    for owner in ("alice", "bob"):
        await jobs.provision(owner)
    rid = await jobs.enqueue("alice", "one", Request(site="pypi", query="requests", teach=True))
    job = await jobs.claim(rid)
    calls = []
    plan = Workflow.model_validate_json(json.dumps(template("pypi")))

    async def read(instance, site, inputs, workflow=None, **kw):
        calls.append((inputs.query, workflow))
        return SimpleNamespace(
            plan=plan, results=[{"name": inputs.query}] if successful or not workflow else []
        )

    monkeypatch.setattr(worker, "run", read)
    if not successful:
        with pytest.raises(Stop, match="REHEARSAL_FAILED"):
            await worker.perform(jobs, job, None, Usage())
        assert not (await jobs.runs("alice", rid))[0]["patch"]
        return
    await worker.perform(jobs, job, None, Usage())
    assert calls == [("requests", None), ("fastapi", plan)]
    stats = (await insights.stats(jobs, "alice"))[0]
    assert stats["taught"] == 1 and stats["repairs"] == stats["replays"] == 0
    change = Change(parent=1, run_id=rid)
    with pytest.raises(Stop, match="UNVERIFIED_PATCH"):
        await jobs.change("bob", "pypi", change)
    assert await jobs.change("alice", "pypi", change) == 2
    with pytest.raises(Stop, match="STALE_VERSION"):
        await jobs.change("alice", "pypi", change)
    next_run = await jobs.enqueue("alice", "two", Request(site="pypi", query="pip"))
    assert (await jobs.claim(next_run))["version"] == 2


def test_estimates_only_use_matching_results():
    from benchmarks.replay_report import summarize

    rows = []
    for term in ["same", "different", "blocked"]:
        for method in ["plan", "replay"]:
            row = {
                "site": "jobs",
                "method": method,
                "query": term,
                "tokens": 12 if method == "plan" else 0,
                "calls": int(method == "plan"),
                "ms": 40,
            }
            if term != "blocked":
                row["results"] = [term if term == "same" else method]
            rows.append(row)
    (summary,) = summarize(rows)
    assert summary["pairs"] == 1 and summary["tokens"] == 12 and summary["replay_tokens"] == 0


def test_planner_baseline_matches_recorded_pairs():
    from pathlib import Path

    from benchmarks.replay_report import estimates, summarize

    root = Path(__file__).resolve().parents[1]
    metadata, *rows = map(json.loads, (root / "docs/replay/cost.jsonl").read_text().splitlines())
    assert metadata["model"] == "qwen2.5:3b"
    summary = list(summarize(rows))
    assert estimates(summary) == json.loads((root / "frontend/src/baseline.json").read_text())
    assert sum(r["pairs"] for r in summary) == 6
    assert sum(r["plan_tokens"] for r in summary) == 599
    assert sum(r["attempts"]["plan"]["tokens"] for r in summary) == 842
    assert sum(r["attempts"]["replay"]["calls"] for r in summary) == 0
