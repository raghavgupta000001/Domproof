"""Local dashboard smoke test. Requires a running API and worker. No external websites."""

import argparse
import json
import math
import statistics
import time
import uuid
from pathlib import Path

import httpx

ROOM = {"room": "Atlas Hall", "date": "2027-03-15", "time": "14:00", "seats": 24}
CASES = [
    ("read", {"site": "lab", "query": "robotics"}, "completed"),
    ("empty", {"site": "lab", "query": "no results", "case": "empty"}, "completed"),
    ("alias", {"site": "lab", "query": "biology", "case": "alias"}, "completed"),
    ("duplicates", {"site": "lab", "query": "courses", "case": "duplicate"}, "failed"),
    ("unavailable", {"site": "lab", "query": "history", "case": "503"}, "failed"),
    ("challenge", {"site": "lab", "query": "books", "case": "challenge"}, "failed"),
    ("private", {"site": "timetable"}, "completed"),
    ("approve", {"site": "booking", "booking": ROOM}, "completed"),
    ("deny", {"site": "booking", "booking": ROOM}, "denied"),
]


def wait(c, rid):
    stop = time.monotonic() + 180
    while time.monotonic() < stop:
        r = c.get("/api/runs/" + rid).raise_for_status().json()
        if r["state"] not in {"queued", "running"}:
            return r
        time.sleep(0.2)
    raise TimeoutError(rid)


def measure(c, other, case, data, expected):
    key = uuid.uuid4().hex
    start = time.monotonic()

    def submit():
        return (
            c.post("/api/runs", json=data, headers={"Idempotency-Key": key})
            .raise_for_status()
            .json()["id"]
        )

    rid = submit()
    if submit() != rid or other.get("/api/runs/" + rid).status_code != 404:
        raise RuntimeError("Idempotency or session boundary failed")
    r = wait(c, rid)
    if r["state"] == "awaiting_approval":
        proof = {
            "token": r["token"],
            "version": r["version"],
            "booking": ROOM,
            "approve": case == "approve",
        }
        url = "/api/runs/" + rid + "/decision"
        if other.post(url, json=proof).status_code != 404:
            raise RuntimeError("Wrong session could decide")
        if c.post(url, json={**proof, "booking": {**ROOM, "seats": 25}}).status_code != 409:
            raise RuntimeError("Changed request was accepted")
        c.post(url, json=proof).raise_for_status()
        r = wait(c, rid)
    correct = r["state"] == expected
    if case == "alias":
        correct = correct and bool(r["patch"])
    if case == "approve":
        correct = (
            correct
            and len(r["result"] or []) == 1
            and r["result"][0]["name"].startswith("Receipt DP-")
        )
    if case == "empty":
        correct = correct and r["result"] == []
    if case in {"duplicates", "unavailable", "challenge"}:
        correct = (
            correct
            and r["error"]
            == {
                "duplicates": "AMBIGUOUS_CONTROL",
                "unavailable": "HTTP_503",
                "challenge": "ACCESS_CHALLENGE",
            }[case]
            and r["patch"] is None
        )
    if case == "unavailable":
        correct = correct and r["attempt"] == 3
    return {
        "case": case,
        "state": r["state"],
        "expected": expected,
        "passed": correct,
        "error": r["error"],
        "elapsed_ms": round((time.monotonic() - start) * 1000),
        "calls": r["calls"],
        "tokens": r["tokens"],
        "attempt": r["attempt"],
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--url", default="http://127.0.0.1:8097")
    p.add_argument("--rounds", type=int, default=1)
    p.add_argument("--output", type=Path, default=Path("smoke-report.json"))
    args = p.parse_args()
    if args.rounds < 1:
        p.error("Provide at least one round")
    rows = []
    with httpx.Client(base_url=args.url) as c, httpx.Client(base_url=args.url) as other:
        for client in (c, other):
            client.get("/api/session").raise_for_status()
        for _ in range(args.rounds):
            for case in CASES:
                rows.append(measure(c, other, *case))
                print(rows[-1], flush=True)
    values = sorted(r["elapsed_ms"] for r in rows if r["state"] == "completed")
    report = {
        "cases": len(rows),
        "passed": sum(r["passed"] for r in rows),
        "completed": len(values),
        "median_completed_ms": statistics.median(values) if values else None,
        "p95_completed_ms": values[math.ceil(len(values) * 0.95) - 1] if values else None,
        "checks": rows,
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    if report["passed"] != len(rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
