import os
from pathlib import Path

Path(".domproof").mkdir(exist_ok=True)
from playwright.sync_api import sync_playwright

url = os.getenv("DOMPROOF_TEST_URL", "http://127.0.0.1:8097")
with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as b:
    ctx = b.new_context(viewport={"width": 1360, "height": 870})
    p = ctx.new_page()
    p.on("pageerror", lambda e: print(e, flush=True))
    p.on("console", lambda e: print(e.text[:150], flush=True) if e.type == "error" else None)
    p.goto(url)
    p.set_default_timeout(45000)
    p.get_by_text("API connected").wait_for()

    def click(t):
        p.get_by_role("button", name=t, exact=True).click()

    def start(t):
        p.get_by_role("button", name=t).first.click()
        click("Start run")
        p.get_by_text("Step timeline").wait_for()

    def state(t):
        p.locator("dialog .badge").get_by_text(t).or_(
            p.locator("dialog .badge", has_text=t)
        ).first.wait_for()

    def shot(name):
        p.wait_for_timeout(320)
        p.screenshot(path=".domproof/dp2_" + name + ".png", full_page=True)

    shot("home")
    click("Teach workflow")
    form = p.locator("dialog")
    form.locator("select").first.select_option("jobs")
    form.locator("input[name=query]").fill("intern")
    click("Record and verify")
    state("Completed")
    assert form.locator(".compiled li").count() == 3
    click("Save as v2")
    form.get_by_text("Saved as v2").wait_for()
    click("Run again")
    p.locator("dialog input[name=query]").fill("latest")
    click("Start run")
    state("Completed")
    assert "v2" in form.inner_text()
    click("Close")
    click("Insights")
    p.locator(".usage").wait_for()
    numbers = p.request.get(url + "/api/insights").json()["sites"][0]
    assert numbers["replays"] == numbers["taught"] == 1
    assert numbers["local_calls"] == numbers["cloud_calls"] == 0
    assert numbers["repairs"] == 0
    assert "≈ 98" in p.locator(".usage").inner_text()
    p.set_viewport_size({"width": 390, "height": 844})
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
    p.set_viewport_size({"width": 1360, "height": 870})
    click("Workflows")
    start("Room booking")
    state("Needs approval")
    shot("approve")
    click("Approve booking")
    state("Completed")
    p.get_by_text("Receipt DP-").wait_for()
    click("Close")
    start("Selector repair")
    state("Completed")
    click("Save as v2")
    p.get_by_text("Saved as v2").wait_for()
    shot("patch")
    click("Close")
    p.locator(".card", has_text="Selector repair").get_by_text("Version history").click()
    click("Restore")
    click("Restore v1 as a new version")

    start("Room booking")
    state("Needs approval")
    click("Close")
    shot("activity")
    p.set_viewport_size({"width": 390, "height": 844})
    shot("mobile")
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
    print("passed")
