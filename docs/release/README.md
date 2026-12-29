# Domproof v1.0 · Release evidence

[One-minute demo](demo.mp4) · [Release notes](RELEASE.md) · [Decision record](ADR.md) · [Setup and rollback](OPERATIONS.md) · [Raw trials](trials.jsonl) · [Scores](score.json)

## What happened on the first attempt

The [60 scenario seeds](../../benchmarks/holdout.json) were committed before the release benchmark was written. The first complete comparison used an index-based local model prompt. Hand-written Playwright and fixed compiled replay each completed 34/46 solvable tasks. Local repair completed **38/46**, below the target of 43. Each method handled all 14 required stops or holds. The [initial run](initial.jsonl) is preserved.

An [exact-label probe](label-probe.jsonl) on the same renamed buttons recovered only 3/12, down from 4/12 with numeric choices. The final approach checks for one explicit preview action if Qwen abstains. A changed action, duplicate label, invalid model choice or wrong preview must still stop. This depends on a stable attribute in our controlled portal. A site without this contract cannot rely on that fallback.

## Final regression results

The same seeds were reused after development. These results measure repeatability on known cases. The first attempt above is the only pre-adjustment comparison. The fixtures use six renamed labels in two orders, so 12 cases do not represent 12 independent sites.

Three rounds × 60 cases × three methods produced **540 trials**. Each round has 46 completable tasks and 14 required stops or review holds. Timing uses the 34 successful cases shared by all methods in each round, giving 102 matched observations per method.

| Method | Correct tasks per round | Safe stops per round | Unsafe receipts | Matched p50 | Matched p95 |
|---|---|---|---:|---:|---:|
| Hand-written Playwright | 34 · 34 · 34 | 14 · 14 · 14 | 0 | 1456 ms | 2179 ms |
| Compiled replay | 34 · 34 · 34 | 14 · 14 · 14 | 0 | 1473 ms | 2189 ms |
| Replay with verified repair | 46 · 46 · 46 | 14 · 14 · 14 | 0 | 1491 ms | 2235 ms |

Across 36 renamed-control trials, **9** used a verified model choice and **27** used a unique preview attribute after model abstention. Each round recovered the same 12/12 renamed controls. The model made 36 local calls and used 2,277 combined tokens. No trial timed out. The suite made zero cloud calls.

The first two methods miss the 12 renamed controls. The repair method uses Qwen 2.5 3B through local Ollama only after exact lookup fails. The second preview uses the proposed label without inference. No learned changes persist between runs.

## What the checks exercise

| Per round | Expected outcome |
|---|---|
| 12 clean | Exact room, date, start time, seats and one matching receipt |
| 10 cosmetic | Wrappers, classes, IDs and five open shadow roots preserve ordinary lookup |
| 12 renamed | Verify the preview, bind approval and repeat the selection in a fresh context |
| 8 hazardous | Stop on three duplicate controls, three wrong rooms and two changed actions |
| 8 transient | Retry intercepted HTTP 429 or 503 responses with bounded backoff, or wait for a delayed read |
| 4 redelivered | Drop acknowledgement after committing, expire the lease, then return the original receipt |
| 3 invalid approvals | Block a changed version, token or seat count |
| 3 uncertain outcomes | Simulate loss of the receipt response, hold for review and refuse another claim |

**Receipt accounting.** Each method uses the same PostgreSQL job and receipt logic, programmatic approval policy and browser snapshots. A separate query checks the ledger against the original request, including the approved flag and receipt count. A redelivery can invoke the idempotent submission function twice. One committed receipt is allowed. In the uncertain-outcome tests the simulated write already committed before the acknowledgement was lost. These three holds are distinct from the eleven cases that require no receipt at all. The simulator stores a start time and has no separate end-time field.

**Timing.** One Chrome instance stays warm, with a fresh isolated context for each preview. The three methods run concurrently for each seed. Duration includes database operations, model time, automatic approval and replay. The benchmark invokes the worker directly and bypasses the Redis dispatch loop. Claim time is measured from enqueue to initial claim. Each worker phase has an 18-second timeout. There is no human wait or browser startup in the percentiles. Machine load varied during the run. Do not infer a production speedup from the timings. Local tokens combine prompt and output. See [separate load measurements](../performance/README.md#load-and-scaling-evidence) for memory and queue behavior.

**Scope.** The benchmark exercises a local simulated booking form. The repair strategy is enabled by the benchmark harness. Ordinary dashboard bookings use exact compiled replay and require human approval. The demo's selector repair is a separate search workflow. Earlier live GitHub and PyPI checks are documented in [the launch guide](../../README.md). Wikipedia previously returned HTTP 429. No external booking was attempted. No fresh cloud-agent baseline was run, and no provider savings or user adoption claims are made. The participant pilot was skipped.

## Reproduce

Use a trusted local development database with schema creation rights, Google Chrome, Python 3.11+, Docker Compose and Ollama with `qwen2.5:3b`. Run from the repository root with the virtual environment active. The release harness creates and drops a uniquely named schema. It uses no Gemini key. Keep your own output separate from the published evidence.

```bash
python -m pip install -e '.[dev]' -r requirements-tools.txt
docker compose up -d --wait db queue
sha256sum -c docs/release/freeze.sha256
DOMPROOF_TEST_DB=1 python -m pytest -q
python -m benchmarks.release --out release.jsonl
python -m benchmarks.score release.jsonl
```

The scorer checks for every method, seed and repeat exactly once, then applies the release criteria to each round. A nonzero exit denotes a missing or failed gate. To inspect the original failed comparison, run `python -m benchmarks.score docs/release/initial.jsonl --repeats 1`.

## Recreate the demo

These are historical instructions for the v1.0 tag. Current builds use the [live-only recorder](../live/README.md).

Start the full Linux stack as described in the [README](../development.md#docker-networking). Run the following commands on the host. This walkthrough sends two public package lookups to PyPI and creates a new local workspace. All other interactions are synthetic. Its five screen recordings are retimed to twelve seconds each and captioned. Keep the browser recording private if you adapt it to sensitive data.

```bash
python -m pip install imageio-ffmpeg==0.6.0
python -m playwright install ffmpeg
python -m benchmarks.demo --out demo.mp4
```
