from pathlib import Path

Path(".domproof").mkdir(exist_ok=True)
from playwright.sync_api import sync_playwright

url = "http://127.0.0.1:8097"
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
    p.get_by_text("Newer workflow version available").wait_for()
    shot("patch")
    click("Close")
    p.locator(".card", has_text="Selector repair").get_by_text("Version history").click()
    click("Restore")
    click("Restore v1 as a new version")
    click("Overview")
    start("PyPI package")
    state("Completed")
    click("Close")
    click("Workflows")
    start("Room booking")
    state("Needs approval")
    click("Close")
    shot("activity")
    p.set_viewport_size({"width": 390, "height": 844})
    shot("mobile")
    assert p.evaluate("document.documentElement.scrollWidth <= innerWidth")
    print("passed")
