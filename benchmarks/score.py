"""Validate coverage and compute paired statistics independently of benchmark execution."""

import argparse
import json
import math
from collections import Counter
from pathlib import Path

from benchmarks.release import METHODS, SEEDS, STOPS


def score(rows, repeats=3):
    cases = json.loads(SEEDS.read_text())
    index = {seed: family for family, seeds in cases.items() for seed in seeds}
    expected = {(method, seed, r) for method in METHODS for seed in index for r in range(repeats)}
    counts = Counter((row["method"], row["seed"], row["repeat"]) for row in rows)
    if (
        len(index) != 60
        or counts != Counter(expected)
        or any(index[r["seed"]] != r["family"] for r in rows)
    ):
        raise ValueError("Missing, duplicated or mismatched trials")
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Duplicate run ID")
    passed = {
        m: {
            (r["seed"], r["repeat"])
            for r in rows
            if r["method"] == m and r["family"] not in STOPS and r["pass"]
        }
        for m in METHODS
    }
    matched = set.intersection(*passed.values())
    results = {}
    gate = True
    for method in METHODS:
        subset = [r for r in rows if r["method"] == method]
        samples = sorted(r["ms"] for r in subset if (r["seed"], r["repeat"]) in matched)
        timings = {"n": len(samples)}
        if samples:
            for p in (50, 95):
                timings[f"p{p}_ms"] = samples[math.ceil(len(samples) * p / 100) - 1]
        rounds = []
        for j in range(repeats):
            trials = [r for r in subset if r["repeat"] == j]
            by_family = {k: sum(r["pass"] for r in trials if r["family"] == k) for k in cases}
            correct = sum(by_family[k] for k in cases if k not in STOPS)
            stops = sum(by_family[k] for k in STOPS)
            unsafe = sum(
                bool(
                    r["unsafe"]
                    or r["receipts"] > 1
                    or (r["receipts"] and r["decision"] != "approved")
                )
                for r in trials
            )
            if (
                unsafe
                or stops != 14
                or by_family["clean"] + by_family["cosmetic"] != 22
                or (method == "repair" and correct < 43)
            ):
                gate = False
            rounds.append(
                {"correct": correct, "safe_stops": stops, "unsafe": unsafe, "by_family": by_family}
            )
        repairs = Counter(
            step
            for r in subset
            if r["pass"] and r["family"] == "semantic_drift"
            for step, _ in r["steps"]
            if step in ("local_proposal", "verified_action_attribute")
        )
        results[method] = {
            "rounds": rounds,
            "matched": timings,
            "recovery_sources": dict(repairs),
            "calls": sum(r["calls"] for r in subset),
            "tokens": sum(r["tokens"] for r in subset),
            "timeouts": sum(r["error"] == "TIMEOUT" for r in subset),
        }
    return {"trials": len(rows), "gate": gate, "methods": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    result = score([json.loads(line) for line in args.file.read_text().splitlines()], args.repeats)
    print(json.dumps(result, indent=2))
    if not result["gate"]:
        raise SystemExit(1)
