import json

import httpx
import pytest
import pytest_asyncio

from domproof import lab, models
from domproof.browser import browser, run
from domproof.workflow import Inputs, Stop

Q = Inputs(query="queue & compiler", limit=2)


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def chrome():
    async with browser() as b:
        yield b


pytestmark = pytest.mark.asyncio(loop_scope="module")


async def test_lab_trace_replay_and_isolation(chrome):
    one = await run(chrome, "lab", Q)
    two = await run(chrome, "lab", Inputs(query="other", limit=1), one.plan)
    assert len(one.results) == 2 and len(two.results) == 1 and one.plan == two.plan
    assert not chrome.contexts
    assert (await run(chrome, "lab", Q, one.plan, case="alias")).method == "alias"
    assert (await run(chrome, "lab", Q, one.plan, case="empty")).results == []
    with pytest.raises(Stop, match="SITE_MISMATCH"):
        await run(chrome, "github", Q, one.plan)
    with pytest.raises(Stop, match="SYNTHETIC_ONLY"):
        await run(chrome, "github", Q, case="empty")


@pytest.mark.parametrize(
    "case,code",
    [
        ("duplicate", "AMBIGUOUS_CONTROL"),
        ("challenge", "ACCESS_CHALLENGE"),
        ("503", "HTTP_503"),
        ("rename", "SELECTOR_DRIFT"),
    ],
)
async def test_fail_closed(chrome, case, code):
    with pytest.raises(Stop, match=code):
        await run(chrome, "lab", Q, case=case)


async def test_verified_repair(chrome, monkeypatch):
    calls = []

    async def suggest(labels):
        calls.append(labels)
        return 1

    monkeypatch.setattr(models, "suggest", suggest)
    wf = (await run(chrome, "lab", Q)).plan
    repaired = await run(chrome, "lab", Q, wf, case="rename", mode="local")
    assert repaired.plan.label == "Search repositories"
    fresh = await run(chrome, "lab", Q, repaired.plan, case="rename")
    assert fresh.method == "exact" and len(calls) == 1
    with pytest.raises(Stop, match="WRONG_DESTINATION"):
        await run(chrome, "lab", Q, wf, case="wrong", mode="local")


async def test_corrupt_links(chrome, monkeypatch):
    original = lab.response

    def corrupt(url, case):
        status, body = original(url, case)
        return status, body.replace('href="/sample', 'href="https://other.invalid/sample')

    monkeypatch.setattr(lab, "response", corrupt)
    with pytest.raises(Stop, match="BAD_REPOSITORY_LINK"):
        await run(chrome, "lab", Q)


async def test_cloud_adapter_simulation(chrome, monkeypatch):
    seen = []

    async def post(self, url, *, headers, json):
        seen.append(json)
        assert headers["x-goog-api-key"] == "fake"
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "candidates": [
                    {
                        "content": {
                            "parts": [
                                {
                                    "text": '{"choice":"Search repositories","steps":["click","fill","enter","verify","extract"]}'
                                }
                            ]
                        }
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    monkeypatch.setenv("GEMINI_API_KEY", "fake")
    monkeypatch.setenv("DOMPROOF_GEMINI_MODEL", "gemini-test")
    monkeypatch.setenv("DOMPROOF_GEMINI_CALL_CEILING_USD", "0.02")
    monkeypatch.setenv("DOMPROOF_CLOUD_BUDGET_USD", "0.01")
    with pytest.raises(Stop, match="CLOUD_BUDGET_REQUIRED"):
        await models.gemini(lab.DISCOVERY)
    with pytest.raises(Stop, match="SYNTHETIC_ONLY"):
        await models.gemini(["private"])
    monkeypatch.setenv("DOMPROOF_CLOUD_BUDGET_USD", "0.02")
    result = await run(chrome, "lab", Q, discovery="gemini", case="rename")
    assert result.method == "gemini" and len(seen) == 1 and Q.query not in json.dumps(seen)
    assert len(result.trace) == 6
