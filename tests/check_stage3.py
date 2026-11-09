"""Exercise a real stdio MCP client, dashboard, worker and scheduler on the loopback stack."""

import asyncio
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from playwright.async_api import async_playwright, expect

BASE = "http://127.0.0.1:8097"


async def check():
    async with async_playwright() as pw, await pw.chromium.launch(channel="chrome") as browser:
        page = await browser.new_page(viewport={"width": 1360, "height": 840})
        page.set_default_timeout(12000)

        async def click(name):
            await page.get_by_role("button", name=name, exact=True).click()

        await page.goto(BASE)
        await page.get_by_text("API connected").wait_for()
        await click("Schedules")
        await click("New schedule")
        await page.locator("dialog select").first.select_option("lab")
        await page.locator("input[name=start]").fill(
            (datetime.now() + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M")
        )
        await page.locator("select[name=every]").select_option("1440")
        await click("Schedule run")
        await page.get_by_text("Every 24 hours").wait_for()
        Path(".domproof").mkdir(exist_ok=True)
        await page.screenshot(path=".domproof/schedule.png")
        await page.set_viewport_size({"width": 390, "height": 844})
        assert await page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        await click("Cancel schedule")
        await page.get_by_text("No upcoming runs").wait_for()
        await page.set_viewport_size({"width": 1360, "height": 840})
        await click("Workflows")
        await click("Connect MCP client")
        async with page.expect_response(BASE + "/api/client/issue") as issue:
            await click("Create token")
        token = (await (await issue.value).json())["token"]
        await click("Close")
        server = StdioServerParameters(
            command=sys.executable,
            args=["-m", "domproof.mcp_server"],
            env={"DOMPROOF_MCP_TOKEN": token},
        )
        async with stdio_client(server) as (read, write), ClientSession(read, write) as client:
            await client.initialize()
            assert {t.name for t in (await client.list_tools()).tools} == {
                "search",
                "status",
                "timetable",
                "preview_booking",
            }
            assert (await client.call_tool("approve", {})).isError
            booking = {"room": "Atlas Hall", "date": "2027-02-19", "time": "14:00", "seats": 12}
            result = await client.call_tool(
                "preview_booking", {"booking": booking, "request_id": "sample"}
            )
            assert not result.isError, result.content
            rid = result.structuredContent["id"]
            for _ in range(40):
                row = (await client.call_tool("status", {"run_id": rid})).structuredContent
                if row["state"] == "awaiting_approval":
                    break
                await asyncio.sleep(0.25)
            assert "token" not in row and row["state"] == "awaiting_approval"
            await page.get_by_role("button", name="Approvals", exact=False).first.click()
            await page.locator(".table").get_by_text("Atlas Hall", exact=False).first.click()
            await click("Deny")
            await expect(page.locator("dialog .badge")).to_have_text("Denied")
            await click("Close")
            assert (await client.call_tool("status", {"run_id": rid})).structuredContent[
                "state"
            ] == "denied"
            await click("Workflows")
            await click("Connect MCP client")
            await click("Revoke access")
            await page.get_by_text("Access revoked.").wait_for()
            assert (await client.call_tool("status", {"run_id": rid})).isError
        await click("Close")
        resp = await page.request.post(
            BASE + "/api/schedules",
            headers={"Idempotency-Key": "once"},
            data={
                "request": {"site": "lab", "query": "upcoming"},
                "start_at": (datetime.now(UTC) + timedelta(seconds=2)).isoformat(),
            },
        )
        assert resp.ok
        for _ in range(45):
            rows = await (await page.request.get(BASE + "/api/runs")).json()
            if rows[0]["site"] == "lab" and rows[0]["state"] == "completed":
                break
            await asyncio.sleep(0.3)
        assert len(rows) == 2 and rows[0]["result"][0]["name"] == "sample/repo-1"
        print("Dashboard, MCP approval boundaries, revocation and scheduled replay passed")


if __name__ == "__main__":
    asyncio.run(check())
