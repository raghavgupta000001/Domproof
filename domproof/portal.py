"""Offline campus test portal. Every run gets a fresh, isolated account context."""

from time import monotonic

from .workflow import Stop

FORM = """<!doctype html><form>
<label>Room<select name="room"><option>Atlas Hall</option><option>Orion Hall</option></select></label>
<label>Date<input type="date" name="date"></label>
<label>Time<input type="time" name="time"></label>
<label>Seats<input type="number" name="seats"></label>
<button>Preview</button></form><output></output>
<script>document.querySelector('form').onsubmit=e=>{
 e.preventDefault()
 document.querySelector('output').textContent=JSON.stringify(Object.fromEntries(new FormData(e.target)))
}</script>"""


async def visit(instance, job, observe):
    import json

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
                FORM
                if job["site"] == "booking"
                else f"""<!doctype html><main><h1>Student {user}</h1>
            <p>09:00 · {("Algorithms" if int(user, 16) % 2 else "Distributed systems")}</p>
            <p>14:00 · Database lab</p></main>"""
            )
            await route.fulfill(body=html, content_type="text/html; charset=utf-8")

        await ctx.route("**/*", intercept)
        page = await ctx.new_page()
        page.set_default_timeout(3000)
        await page.goto(origin)
        await observe("open", round(1000 * (monotonic() - start)))
        if job["site"] == "timetable":
            if await page.locator("h1").inner_text() != "Student " + user:
                raise Stop("WRONG_ACCOUNT")
            await observe("verify", 0)
            return [{"name": line} for line in await page.locator("main p").all_inner_texts()]
        data = job["request"]["booking"]
        start = monotonic()
        await page.get_by_label("Room").select_option(data["room"])
        for key in ("date", "time", "seats"):
            await page.get_by_label(key.title()).fill(str(data[key]))
        await page.get_by_role("button", name="Preview").click()
        preview = json.loads(await page.locator("output").inner_text())
        preview["seats"] = int(preview["seats"])
        if data != preview:
            raise Stop("PREVIEW_MISMATCH")
        await observe("preview", round(1000 * (monotonic() - start)))
        return preview
