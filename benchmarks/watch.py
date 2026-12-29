"""Exercise a saved public lookup, dashboard replay and a one time scheduled read."""

import argparse
import json
import os
import time
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright


def run(out):
    out.mkdir(parents=True, exist_ok=True)
    ext = Path("extension").resolve()
    base = "http://127.0.0.1:8097"
    with (
        sync_playwright() as pw,
        TemporaryDirectory() as profile,
        pw.chromium.launch_persistent_context(
            profile,
            headless=True,
            channel="chromium",
            executable_path=os.getenv("DOMPROOF_CHROMIUM_PATH"),
            args=[f"--disable-extensions-except={ext}", f"--load-extension={ext}"],
            viewport={"width": 1400, "height": 940},
        ) as ctx,
    ):
        popup = ctx.pages[0]
        popup.goto("chrome://extensions/")
        eid = popup.locator("extensions-item").first.get_attribute("id")
        popup.goto(f"chrome-extension://{eid}/popup.html")
        source = ctx.new_page()
        response = source.goto("https://www.python.org/jobs/", wait_until="domcontentloaded")
        assert response.ok
        links = source.locator(".listing-company-name > a").evaluate_all(
            "es=>es.map(e=>[e.href,e.innerText.trim()])"
        )
        assert links
        # Use the extension's real parser and storage. A headless tab cannot click
        # the toolbar icon to grant activeTab, so supply the loaded URL explicitly.
        awaitable = """async url=>{
          const {capture}=await import('./capture.mjs');
          const item=capture(url);
          if(!item)throw Error('Capture failed');
          await chrome.storage.local.set({saved:[item]})
        }"""
        popup.evaluate(awaitable, source.url)
        popup.reload()
        with ctx.expect_page() as opened:
            popup.get_by_role("button", name="Review", exact=True).click()
        page = opened.value
        page.set_default_timeout(30000)
        page.get_by_text("Review lookup", exact=True).wait_for()
        assert (
            page.url == base + "/" and page.locator("input[name=query]").input_value() == "latest"
        )
        api = page.request
        assert api.get(base + "/api/runs").json() == []
        page.locator("input[name=query]").fill("intern")
        with page.expect_response(base + "/api/runs") as posted:
            page.get_by_role("button", name="Start run").click()
        rid = posted.value.json()["id"]
        records = []

        def save(rid):
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                row = api.get(base + "/api/runs/" + rid).json()
                if row["state"] not in {"queued", "running"}:
                    break
                time.sleep(0.4)
            print(row["site"], row["state"], row["error"], row["result"], flush=True)
            records.append(
                {
                    k: row[k]
                    for k in (
                        "id",
                        "site",
                        "created",
                        "finished",
                        "state",
                        "error",
                        "version",
                        "attempt",
                        "result",
                        "calls",
                        "cloud_calls",
                        "patch",
                        "request",
                    )
                }
            )
            (out / "runs.json").write_text(json.dumps(records, indent=2) + "\n")
            assert row["state"] == "completed"
            return row["result"]

        items = save(rid)
        assert all([x["url"], x["name"]] in links for x in items)
        page.locator("dialog .badge.completed").wait_for()
        page.screenshot(path=out / "jobs.png")
        page.get_by_role("button", name="Schedule lookup").click()
        assert page.locator("input[name=query]").input_value() == "intern"
        assert page.locator("select[name=every]").input_value() == "1440"
        page.get_by_role("button", name="Close", exact=True).click()

        def post(path, body):
            r = api.post(
                base + "/api/" + path, data=body, headers={"Idempotency-Key": uuid.uuid4().hex}
            )
            assert r.ok, r.text()
            return r.json()["id"]

        package = {"site": "pypi", "query": "fastapi", "limit": 1, "repair": True}
        release = save(post("runs", package))
        meta = api.get("https://pypi.org/pypi/fastapi/json", max_redirects=0)
        assert meta.ok and release[0]["name"] == "fastapi " + meta.json()["info"]["version"]
        post(
            "schedules",
            {
                "request": package,
                "start_at": page.evaluate("new Date(Date.now()+5500).toISOString()"),
            },
        )
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            rows = api.get(base + "/api/runs").json()
            if len(rows) == 3:
                break
            time.sleep(0.5)
        assert len(rows) == 3
        assert save(rows[0]["id"]) == release
        report = api.get(base + "/api/insights").json()
        assert not report["changes"] and sum(s["completed"] for s in report["sites"]) == 3
        (out / "insights.json").write_text(json.dumps(report, indent=2) + "\n")
        page.get_by_role("button", name="Insights", exact=True).click()
        page.locator(".performance:not(.columns)").first.wait_for()
        page.screenshot(path=out / "insights.png", full_page=True)
        page.set_viewport_size({"width": 390, "height": 844})
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        page.screenshot(path=out / "mobile.png", full_page=True)
        print("Live checks passed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path(".domproof/watch"))
    run(parser.parse_args().out)
