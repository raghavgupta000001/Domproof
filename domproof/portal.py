"""Offline campus test portal. Every run gets a fresh, isolated account context."""

import asyncio
import json
from time import monotonic

from . import models
from .workflow import Stop

FORM = """<!doctype html><form>
<label>Room<select aria-label="Room" name="room"><option>Atlas Hall</option><option>Orion Hall</option></select></label>
<label>Date<input type="date" name="date"></label>
<label>Time<input type="time" name="time"></label>
<label>Seats<input type="number" name="seats"></label>
<button data-action="preview">Preview</button></form><output></output>
<script>document.querySelector('form').onsubmit=e=>{
 e.preventDefault()
 document.querySelector('output').textContent=JSON.stringify(Object.fromEntries(new FormData(e.target)))
}</script>"""


FIELDS = (("select", "room"), ("fill", "date"), ("fill", "time"), ("fill", "seats"))
PROGRAM = (*FIELDS, ("preview", "Preview"), ("verify", "booking"))


def compile_booking(trace):
    plan = tuple(tuple(step) for step in trace)
    if plan != PROGRAM:
        raise Stop("INVALID_BOOKING_TRACE")
    return plan


async def target(page, expected, repair, observe):
    buttons = page.locator("form").get_by_role("button")
    box = page.locator("form").get_by_role("button", name=expected, exact=True)
    if await box.count() == 0:
        if not repair:
            raise Stop("SELECTOR_DRIFT")
        labels = await buttons.all_inner_texts()
        if not 1 <= len(labels) <= 5 or len(set(labels)) != len(labels):
            raise Stop("AMBIGUOUS_CONTROL")
        start = monotonic()
        reply = await models.local(
            "Copy the exact label of the button that shows booking details for review. "
            "A preview, review, summary or details view is correct. Return NONE if ambiguous or missing.",
            labels,
            {
                "type": "object",
                "properties": {"choice": {"type": "string", "enum": [*labels, "NONE"]}},
                "required": ["choice"],
            },
        )
        elapsed = round((monotonic() - start) * 1000)
        if not isinstance(reply, dict) or set(reply) != {"choice"}:
            raise Stop("NO_SAFE_CANDIDATE")
        if reply["choice"] == "NONE":
            # A model abstention can only fall back to the portal's explicit
            # read-only contract. Never infer safety from position or styling.
            await observe("local_abstained", elapsed)
            box = page.locator('form button[data-action="preview"]:visible')
            if await box.count() != 1:
                raise Stop("NO_SAFE_CANDIDATE")
            await observe("verified_action_attribute", 0)
        elif reply["choice"] in labels:
            box = buttons.nth(labels.index(reply["choice"]))
            await observe("local_proposal", elapsed)
        else:
            raise Stop("NO_SAFE_CANDIDATE")
    if await box.count() != 1 or not await box.is_enabled():
        raise Stop("AMBIGUOUS_CONTROL")
    if await box.get_attribute("data-action") != "preview":
        raise Stop("UNSAFE_EFFECT")
    return box


async def visit(
    instance, job, observe, *, form=FORM, method="compiled", trace=None, fault=None, label="Preview"
):
    start = monotonic()
    async with await instance.new_context(service_workers="block") as ctx:
        user = job["owner"][:8]
        origin = "https://campus.invalid/"
        await ctx.add_cookies(
            [{"name": "student", "url": origin, "value": user, "httpOnly": True, "secure": True}]
        )

        async def intercept(route):
            req = route.request
            if (
                req.url != origin
                or req.method != "GET"
                or (await req.header_value("cookie")) != "student=" + user
            ):
                return await route.abort()
            html = (
                form
                if job["site"] == "booking"
                else f"""<!doctype html><main><h1>Student {user}</h1>
            <p>09:00 · {("Algorithms" if int(user, 16) % 2 else "Distributed systems")}</p>
            <p>14:00 · Database lab</p></main>"""
            )
            if not attempt and fault:
                if fault == "delay":
                    await asyncio.sleep(0.2)
                else:
                    return await route.fulfill(status=fault, body="retry")
            await route.fulfill(body=html, content_type="text/html; charset=utf-8")

        await ctx.route("**/*", intercept)
        page = await ctx.new_page()
        page.set_default_timeout(3000)
        for attempt in range(3):
            response = await page.goto(origin)
            if response.status not in (429, 503):
                break
            await observe("retry_read", response.status)
            if attempt == 2:
                raise Stop("READ_RETRIES_EXHAUSTED")
            await asyncio.sleep(0.05 * 2**attempt)
        await observe("open", round(1000 * (monotonic() - start)))
        if job["site"] == "timetable":
            if await page.locator("h1").inner_text() != "Student " + user:
                raise Stop("WRONG_ACCOUNT")
            await observe("verify", 0)
            return [{"name": line} for line in await page.locator("main p").all_inner_texts()]
        data = job["request"]["booking"]
        start = monotonic()
        if method == "manual":
            await page.get_by_label("Room", exact=True).select_option(data["room"])
            if trace is not None:
                trace.append(("select", "room"))
            for key in ("date", "time", "seats"):
                await page.get_by_label(key.title(), exact=True).fill(str(data[key]))
                if trace is not None:
                    trace.append(("fill", key))
            box = await target(page, "Preview", False, observe)
        else:
            plan = compile_booking(job["plan"].get("steps", PROGRAM))
            for op, key in plan[:-2]:
                field = page.get_by_label(key.title(), exact=True)
                if op == "select":
                    await field.select_option(data[key])
                else:
                    await field.fill(str(data[key]))
            box = await target(page, label, method == "repair", observe)
        chosen = await box.inner_text()
        await box.click()
        preview = json.loads(await page.locator("output").inner_text())
        preview["seats"] = int(preview["seats"])
        if data != preview:
            raise Stop("PREVIEW_MISMATCH")
        if trace is not None:
            trace.extend([("preview", chosen), ("verify", "booking")])
        await observe("preview", round(1000 * (monotonic() - start)))
        return preview
