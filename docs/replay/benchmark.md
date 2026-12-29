# What does replay save?

On 29 December 2026, Domproof ran eight public lookups with a saved workflow and attempted those same eight with a fresh local model plan. **Six pairs returned identical results.** On those pairs the planner used 599 tokens in six calls. Replay used zero.

[Raw observations](cost.jsonl) · [Runner](../../benchmarks/replay_cost.py) · [Scoring](../../benchmarks/replay_report.py) · [Dashboard demo](teach.mp4)

## All attempts

| Site | Queries | Fresh plans completed | Replays completed | Planner tokens | Teach + verify |
| --- | --- | ---: | ---: | ---: | ---: |
| GitHub | `task queues language:Python`, `databases language:Rust` | 0/2 | 2/2 | 243 | 9.345 s |
| PyPI | `requests`, `fastapi` | 2/2 | 2/2 | 199 | 3.056 s |
| Python Job Board | `latest`, `intern` | 2/2 | 2/2 | 196 | 4.733 s |
| Indian Railways | `12951`, `12002` | 2/2 | 2/2 | 204 | 6.137 s |
| **Total** | | **6/8** | **8/8** | **842** | **23.271 s** |

Both GitHub plans failed validation before execution. Those attempts consumed 243 tokens. Their paired replays returned `celery/celery` and `tursodatabase/turso`. Neither failed plan contributes to the matched comparison or the dashboard estimate.

## Six matched lookups

| Metric | Fresh planning | Saved replay |
| --- | ---: | ---: |
| Local model calls | 6 | 0 |
| Input and output tokens | 599 | 0 |
| Elapsed time, excluding setup | 70.109 s | 14.456 s |
| Mean time per lookup | 11.68 s | 2.41 s |
| Cloud API charges | $0 | $0 |

For these three sites, creating and verifying the workflows added 13.926 seconds and zero model calls. Including that work, setup plus six replays took 28.382 seconds. These times describe one local run. Browser startup, queueing and the six-second pauses between attempts are excluded. Other processes were active on the machine, and model loading, caching and website response times can vary.

## What was compared

1. The runner first executes the supported procedure on the live site, compiles the trace in memory and checks it with the second input. Each read requests one result.
2. For fresh planning, Ollama runs `qwen2.5:3b` with the public query, site identifier and an allowlist of actions. The model orders the actions for each request. Domproof supplies the site-specific arguments and rejects invalid sequences. This measures one constrained planning call per task. It does not benchmark a general agent reasoning over screenshots or raw HTML.
3. Replay passes the verified workflow directly to the same Playwright runner. Both methods open fresh browser contexts. Planning runs first on the first query and second on the other. The scorer checks exact equality of the result lists, including names and URLs.
4. Ollama reports prompt and generation token counts. This run used no Gemini key or paid API. Local CPU time and electricity are unpriced. A deterministic hand-written browser script could also use zero tokens.

The small sample cannot establish a production success rate or a general percentage saving. A later dashboard teaching check stopped on a PyPI access challenge. That independent check is outside this dataset. The demo's renamed control is a separate local lab exercise.

## How Insights uses the measurements

The dashboard counts completed typed public replays with no inference over 14 days. It excludes teaching, natural language commands and sites without two matched comparisons. It multiplies each site's count by the mean measured tokens per plan and rounds the sum once. A single eligible PyPI replay therefore displays approximately 100 tokens (99.5 before rounding). Estimates are hypothetical. They do not change measured usage or provider billing.

## Reproduce

Inspect the stored results offline from the repository root.

```bash
python3 -m benchmarks.replay_report
```

For an optional live rerun, follow the [Python setup](../development.md#set-up-a-fresh-checkout) and start Ollama with Qwen 2.5 3B. The command below contacts four public sites and writes results to an ignored directory. Respect website restrictions and stop on challenges.

```bash
mkdir -p .domproof
DOMPROOF_MODEL=qwen2.5:3b python -m benchmarks.replay_cost > .domproof/new-run.jsonl
python -m benchmarks.replay_report .domproof/new-run.jsonl
```

To regenerate the dashboard baseline from the checked-in observations, run `python -m benchmarks.replay_report --baseline frontend/src/baseline.json`.
