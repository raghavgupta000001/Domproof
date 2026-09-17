import json

import pytest
from pydantic import ValidationError

from domproof import models
from domproof.workflow import SPEC, Event, Inputs, Stop, Workflow, compile_trace


def events(q):
    slots = {"$query": q.query, "$limit": q.limit}
    return [Event(op, slots.get(s, s), 1) for op, s in SPEC]


def test_compiler_binds_fields_without_persisting_inputs():
    q = Inputs(query="unusual test phrase")
    wf = compile_trace("lab", "Search GitHub", q, events(q))
    assert q.query not in wf.model_dump_json()
    assert Workflow.model_validate_json(wf.model_dump_json()) == wf
    with pytest.raises(Stop):
        compile_trace("lab", "Search GitHub", Inputs(query="other"), events(q))
    with pytest.raises(ValueError):
        compile_trace("lab", "Search GitHub", q, events(q)[:-1])


@pytest.mark.parametrize(
    "bad",
    [
        {"op": "open", "arg": "https://other.invalid"},
        {"op": "exec", "arg": "document.cookie"},
        {"op": "open", "arg": "{{unbound}}"},
        {"op": "open", "arg": SPEC[0][1], "code": "x"},
    ],
)
def test_untrusted_plan(bad):
    q = Inputs(query="topic")
    data = compile_trace("lab", "Search GitHub", q, events(q)).model_dump(mode="json")
    data["steps"][0] = bad
    with pytest.raises(ValidationError):
        Workflow.model_validate_json(json.dumps(data))


@pytest.mark.parametrize(
    "query,limit",
    [("", 1), ("task", 6), ("a\nb", 1), ("token", True), ("password abc", 1), ("sk-private", 2)],
)
def test_bad_input(query, limit):
    with pytest.raises(ValidationError):
        Inputs(query=query, limit=limit)


@pytest.mark.parametrize(
    "bad", [{"choice": -1}, {"choice": True}, {"choice": 2}, {"choice": 1, "extra": 0}]
)
def test_invalid_choice(bad):
    with pytest.raises(Stop):
        models.validate_choice(bad, 2)


async def test_route(monkeypatch):
    async def local(*args):
        return {"status": "search", "topic": "task queues", "language": "Python", "limit": 4}

    monkeypatch.setattr(models, "local", local)
    q = await models.route("Find three Python repos about task queues")
    assert q == Inputs(query="task queues language:Python", limit=3)
    for text in [
        "Find Python repos about bags",
        "Find Python repos about",
        "List GitHub projects",
        "Delete GitHub projects",
        "Find six GitHub repos about nothing",
        "Find this password on GitHub",
    ]:
        with pytest.raises(Stop):
            await models.route(text)


async def test_bad_planner_output_cannot_run(monkeypatch):
    from domproof.lab import DISCOVERY

    async def unsafe(*args):
        return {"choice": 0, "steps": ["enter", "click", "fill", "extract", "verify"]}

    monkeypatch.setattr(models, "local", unsafe)
    with pytest.raises(Stop, match="FORBIDDEN_PLAN"):
        await models.discover(DISCOVERY, "local")
