"""Real public reads via the running dashboard, API, Redis and Playwright worker."""

import argparse
import json
import time
import uuid
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8097"
CASES = [
    ("rail", "12002"),
    ("pypi", "requests"),
    ("github", "railway timetable language:Python"),
    ("wikipedia", "Indian Railways"),
    ("rail", "12951"),
    ("pypi", "playwright"),
    ("github", "web automation language:TypeScript"),
    ("rail", "22436"),
]


def verify(site, query, row, api):
    if row["state"] != "completed" or not row["result"] or row["site"] != site:
        return False
    items = row["result"]
    if site == "rail":
        return (
            len(items) == 1
            and items[0]["name"].startswith(query + " - ")
            and items[0]["url"].startswith("https://www.indianrail.gov.in/enquiry/SCHEDULE/")
        )
    if site == "pypi":
        response = api.get("https://pypi.org/pypi/" + query + "/json", max_redirects=0)
        return response.ok and items == [
            {
                "name": query + " " + response.json()["info"]["version"],
                "url": "https://pypi.org/project/" + query + "/",
            }
        ]
    if site == "github":
        for item in items:
            if item["url"] != "https://github.com/" + item["name"]:
                return False
            response = api.get("https://api.github.com/repos/" + item["name"], max_redirects=0)
            if not response.ok or response.json()["full_name"] != item["name"]:
                return False
        return True
    return any(
        item["name"] == query
        and item["url"] == "https://en.wikipedia.org/wiki/" + query.replace(" ", "_")
        for item in items
    )


def run(out):
    out.mkdir(exist_ok=True, parents=True)
    report = []
    stopped = set()
    with sync_playwright() as pw, pw.chromium.launch(channel="chrome") as browser:
        page = browser.new_page(viewport={"width": 1400, "height": 960})
        page.goto(BASE)
        page.get_by_text("API connected").wait_for()
        api = page.request
        for i, (site, query) in enumerate(CASES):
            if site in stopped:
                continue
            if i == 0:
                page.get_by_role("button", name="Indian Railways").first.click()
                page.locator("input[name=query]").fill(query)
                with page.expect_response(BASE + "/api/runs") as posted:
                    page.get_by_role("button", name="Start run").click()
                response = posted.value
            else:
                data = (
                    {"prompt": "Find train " + query}
                    if site == "rail"
                    else {"site": site, "query": query, "limit": 2}
                )
                response = api.post(
                    BASE + "/api/runs", data=data, headers={"Idempotency-Key": uuid.uuid4().hex}
                )
            assert response.ok, response.status
            rid = response.json()["id"]
            deadline = time.monotonic() + 160
            while time.monotonic() < deadline:
                row = api.get(BASE + "/api/runs/" + rid).json()
                if row["state"] not in {"queued", "running"}:
                    break
                time.sleep(0.5)
            entry = {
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
                )
            }
            entry["query"] = query
            entry["verified"] = verify(site, query, row, api)
            if not entry["verified"]:
                stopped.add(site)
            report.append(entry)
            print(
                site,
                query,
                entry["state"],
                entry["error"],
                entry["verified"],
                entry["result"],
                flush=True,
            )
            (out / "results.json").write_text(json.dumps(report, indent=2) + "\n")
            if i == 0:
                page.wait_for_timeout(1000)
                page.screenshot(path=out / "train.png")
                page.get_by_role("button", name="Close").click()
            time.sleep(2)
        page.reload()
        page.get_by_text("API connected").wait_for()
        page.get_by_role("button", name="Runs", exact=True).click()
        page.locator(".table button.row").first.wait_for()
        page.screenshot(path=out / "runs.png", full_page=True)
    if not all(r["verified"] for r in report):
        raise SystemExit(1)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=Path(".domproof/live-results"))
    run(p.parse_args().out)
