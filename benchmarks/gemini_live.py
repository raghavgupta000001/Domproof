"""Opt-in paid field confirmation on GitHub through the running Domproof worker."""

import argparse
import json
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8097"


def run(out):
    out.mkdir(parents=True, exist_ok=False)
    with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser:
        page = browser.new_page(viewport={"width": 1400, "height": 1040})
        page.goto(BASE)
        page.get_by_text("API connected").wait_for()
        page.get_by_role("button", name="GitHub repositories").first.click()
        page.locator("input[name=query]").fill("playwright language:Python")
        page.locator("select[name=limit]").select_option("2")
        page.locator("input[name=repair]").check()
        options = page.locator("select[name=cloud]")
        assert options.input_value() == "off"
        options.select_option("confirm")
        with page.expect_response(BASE + "/api/runs") as posted:
            page.get_by_role("button", name="Start run").click()
        assert posted.value.ok
        rid = posted.value.json()["id"]
        deadline = time.monotonic() + 165
        while time.monotonic() < deadline:
            response = page.request.get(BASE + "/api/runs/" + rid)
            assert response.ok
            row = response.json()
            if row["state"] not in {"queued", "running"}:
                break
            time.sleep(0.6)
        record = {
            k: row[k]
            for k in (
                "id",
                "site",
                "version",
                "state",
                "error",
                "created",
                "finished",
                "attempt",
                "result",
                "calls",
                "cloud_calls",
                "cloud_usage",
                "cloud_reserved_usd",
                "cloud_cost_usd",
                "patch",
                "request",
                "events",
            )
        }
        path = out / "run.json"
        path.write_text(json.dumps(record, indent=2) + "\n")
        print(row["state"], row["error"], row["cloud_usage"], row["cloud_reserved_usd"], flush=True)
        assert row["state"] == "completed" and row["result"]
        assert row["cloud_calls"] == 1 and row["cloud_usage"]["http_status"] == 200
        assert any(e["name"] == "gemini_confirmed_field" for e in row["events"])
        assert row["patch"] is None
        page.locator("dialog .badge.completed").wait_for()
        page.locator("dialog").get_by_text(row["cloud_usage"]["model"], exact=False).wait_for()
        page.locator("dialog").screenshot(path=out / "run.png")
        checked = []
        for result in row["result"]:
            assert result["url"] == "https://github.com/" + result["name"]
            response = page.request.get(
                "https://api.github.com/repos/" + result["name"], max_redirects=0
            )
            assert response.ok and response.json()["full_name"] == result["name"]
            checked.append(result["name"])
        record["checked_via_github_api"] = checked
        path.write_text(json.dumps(record, indent=2) + "\n")
        print("Verified", checked)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-paid-call", action="store_true", required=True)
    parser.add_argument("--out", type=Path, default=Path(".domproof/gemini-live"))
    run(parser.parse_args().out)
