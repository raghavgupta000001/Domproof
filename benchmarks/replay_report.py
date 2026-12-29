"""Summarize exact result matches only. Keep failed attempts in the denominator."""

import argparse
import json
from pathlib import Path
from statistics import mean


def totals(rows):
    return {
        "runs": len(rows),
        "successes": sum(bool(r.get("results")) for r in rows),
        **{field: sum(r[field] for r in rows) for field in ("calls", "tokens", "ms")},
    }


def summarize(rows):
    index = {(r["site"], r["method"], r["query"]): r for r in rows}
    if len(index) != len(rows):
        raise ValueError("Duplicate observations")
    for site in sorted({r["site"] for r in rows}):
        trials = [r for r in rows if r["site"] == site]
        pairs = []
        for row in trials:
            if row["method"] != "plan" or not row.get("results"):
                continue
            other = index.get((site, "replay", row["query"]))
            if other and row["results"] == other.get("results"):
                pairs.append((row, other))
        yield {
            "attempts": {
                mode: totals([r for r in trials if r["method"] == mode])
                for mode in ("plan", "replay")
            },
            "site": site,
            "pairs": len(pairs),
            "setup_ms": sum(r["ms"] for r in trials if r["method"] in ("teach", "verify")),
            "tokens": mean(p["tokens"] for p, _ in pairs) if pairs else None,
            **{
                f"{mode}_{field}": sum(pair[i][field] for pair in pairs)
                for field in ("ms", "calls", "tokens")
                for i, mode in enumerate(["plan", "replay"])
            },
        }


def estimates(summary):
    return [
        {"site": r["site"], "tokens": r["tokens"]}
        for r in summary
        if r["pairs"] >= 2 and r["tokens"] and not r["replay_calls"]
    ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, nargs="?", default=Path("docs/replay/cost.jsonl"))
    parser.add_argument(
        "--baseline", type=Path, help="Write the per-site estimate to this JSON path"
    )
    args = parser.parse_args()
    meta, *rows = map(json.loads, args.input.read_text().splitlines())
    summary = list(summarize(rows))
    print(json.dumps({"benchmark": meta, "sites": summary}, indent=2))
    if args.baseline:
        args.baseline.write_text(json.dumps(estimates(summary), indent=2) + "\n")
