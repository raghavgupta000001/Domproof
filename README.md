# Domproof

**v1.0 · Verified browser workflows**

[Watch the 60-second demo](docs/stage4/demo.mp4) · [Benchmark and raw data](docs/stage4/README.md) · [Release notes](docs/stage4/RELEASE.md) · [Architecture](docs/stage4/ADR.md) · [Rollback](docs/stage4/OPERATIONS.md)

Domproof records a constrained browser task, replays it with new inputs and checks the result before accepting a repair. Try a public PyPI lookup or rehearse a simulated booking with approval in the dashboard.

[Open dashboard](http://127.0.0.1:8097) · [API documentation](http://127.0.0.1:8097/docs) · [Scheduling, MCP and Stage 3 results](docs/stage3/README.md) · [Pilot guide](docs/stage2/PILOT.md) · [Roadmap](ROADMAP.md)

![Domproof dashboard showing real activity from the browser smoke test](docs/stage2/dashboard.png)

## Launch

From this project directory on Linux, start the browser worker, React console, FastAPI, Redis and PostgreSQL with Docker Compose.

```bash
docker compose -f compose.yaml -f compose.linux.yaml up -d --build --wait
```

Open **http://127.0.0.1:8097** once the API is ready. The Linux override lets the worker reach the workstation's local Ollama service through host networking. For ordinary typed runs and the offline test scenarios, the portable command `docker compose up -d --build --wait` works on an isolated Compose network. That configuration expects Ollama to be reachable at `host.docker.internal` for model-assisted workflows. The dashboard requires no Gemini key. Cloud experiments run separately.

To stop this workspace while retaining data, use `docker compose -f compose.yaml -f compose.linux.yaml down`. The default database, queue and API ports are 55438, 55439 and 8097. Set `DOMPROOF_DB_PORT`, `DOMPROOF_REDIS_PORT` and `DOMPROOF_PORT` before startup to change the host bindings. The local CLI and smoke tests assume the defaults unless configured separately.

## Release results

The initial synthetic booking benchmark completed **38/46** solvable tasks with local model repair. After adding a fallback for a unique preview action, the combined strategy completed **46/46** in regression testing. Both fixed approaches completed **34/46**. All three methods respected the 14 required stops and holds. See the [full comparison](docs/stage4/README.md) for which recoveries came from the model and which depended on the simulator. No user study was conducted.

## Workload controls

- **Schedules** supports one-time and recurring reads. You can cancel future runs or stop individual jobs from their details.
- **Workflows → Connect MCP client** issues a revocable, 24-hour token. The human dashboard retains booking approval.
- **Repair experiments** recovered two additional synthetic cases with local Qwen and short captions. Gemini and local vision adapters are opt-in and have only been tested with simulated provider responses.
- **Scaling** was exercised on a disposable k3s cluster. All 18 test searches completed through worker recycling and a cancelled job remained cancelled.

See the [setup, limitations and measured results](docs/stage3/README.md) or the [updated résumé entry](docs/resume-entry.tex).

## Try these workflows

| Workflow | Example | Verified behavior |
|---|---|---|
| GitHub repositories | Find three Python repos about task queues | [Qwen extracted the query and GitHub returned three fresh results](docs/stage2/command.json). The typed form skips inference. |
| PyPI package | Look up redis on PyPI | The [first lookup](docs/stage2/pypi.json) and [changed package](docs/stage2/redis-package.json) returned package names, versions and verified project links. |
| Wikipedia search | Search Wikipedia for London | Experimental. The live site returned HTTP 429 during testing. The runner stops on rate limits. |
| Selector repair | Choose the renamed field in Workflows | Try an alias without a model, inspect the change and save a verified version. Restore earlier versions from workflow history. |
| Room booking | Atlas Hall, 12 seats | [Review or deny](docs/stage2/approval.png) a simulated request. An approved mock write has a unique receipt. |
| My timetable | Open from Workflows | A separate offline browser context reads a synthetic schedule for this workspace. No real student portal is connected. |

The overview shows the latest 100 runs for this session. The success rate counts completed, failed and review-required outcomes. Median wall time runs from first start to completion and includes approval waits. Local model tokens come from Ollama. The dashboard never invokes a paid cloud model, so displayed cloud spend is zero. Local compute is excluded.

## Durability and limits

- The API assigns an opaque browser session in an HTTP-only, same-site cookie. Each session has separate runs, approvals and version history. Clearing the cookie loses access to that workspace. PostgreSQL retains run data. This is a local pilot, without user enrollment or production access controls.
- Each new workspace receives built-in plans. Dashboard revisions are separate from CLI teaching history. Submitting a run pins its version. Reuse the same `Idempotency-Key` and payload to retrieve the same run. A different payload conflicts.
- PostgreSQL stores run state, step events and an outbox timestamp together. A dispatcher publishes run IDs to Redis Streams. Workers renew a 20-second lease. Expired jobs are reclaimed. Safe reads restart in a clean context after a crash. Browser tabs are never serialized.
- WebSocket events resume after the last sequence number. OpenTelemetry emits JSON span timings with one trace ID across API, queue and browser. Use `docker compose logs api worker` to correlate a run. Raw prompts and model keys are excluded from span output.
- Approval is single-use, expires in ten minutes and is bound to the original owner, workflow version and exact preview. A separate receipt transaction allows reconciliation after interruption. The guarantee applies only to the controlled local ledger.
- The dashboard is served from the API image. To rebuild locally outside Docker, run `cd frontend && npm ci && npm run build`. Run the API and worker from the project root using `python -m uvicorn domproof.api:app --port 8097` and `python -m domproof.worker` in separate terminals with the virtual environment active and only the database and Redis containers running.

## Service checks

Run these after Python setup. The browser walkthrough uses Chrome and contacts PyPI. The benchmark uses simulated pages, a fresh workspace and no paid API.

```bash
DOMPROOF_TEST_DB=1 python -m pytest -q
python tests/check_dashboard.py
python benchmarks/smoke.py --rounds 1 --output smoke-report.json
```

The [nine-case report](docs/stage2/smoke.json) counts correct refusals as passing checks. Its timings include queueing and polling. A [fresh Compose installation](docs/stage2/clean-smoke.json) also passed the nine checks. The [worker restart trace](docs/stage2/recovery.json) shows a run that completed on its second attempt. Tests also cover conflicting submissions, stale leases, lost acknowledgement after the mock receipt, cross-session reads, cancellation by denial and expired approvals. The [v1.0 suite](docs/stage4/README.md) adds fault injection and ledger checks.

## Command line

[Stage 1 browser recording](docs/stage1/github.webm) · [Browser replay samples](docs/stage1/replays.json)

From the project directory, the virtual environment and GitHub workflow v1 are already set up on the development machine. Start the local database if needed.

```bash
docker compose up -d --wait db queue
.venv/bin/domproof replay 'task queues language:Python' --limit 3
.venv/bin/domproof ask 'Find five Python repositories related to artificial intelligence on GitHub' --headed
```

The typed replay after setup is model-free. The second uses the local Ollama service. Leave off `--headed` on a machine without a display. Output is JSON. For a video, add `--record demo.webm` with a new filename.

## Set up a fresh checkout

Use Python 3.11+, Google Chrome and Docker Compose. The following commands assume Bash.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m playwright install ffmpeg
docker compose up -d --wait db queue
domproof init
domproof teach 'artificial intelligence language:Python'
domproof show
domproof replay 'databases language:Rust' --limit 2
```

For Playwright's bundled browser, install Chromium with `python -m playwright install chromium` and set `export DOMPROOF_BROWSER=chromium`. The default database is a local development instance on 127.0.0.1 port 55438. Set `DOMPROOF_DB_PASSWORD` before first initialization to override the development password, or set `DOMPROOF_DATABASE_URL` to use a separate database. Stop this Compose service with `docker compose stop db`. The named volume retains workflows.

For natural language, discovery or model-assisted repairs, start local Ollama with `qwen2.5:3b` available at 127.0.0.1 port 11434. Set `DOMPROOF_MODEL` to select another installed local model. Typed replay and deterministic tests work without Ollama.

## How it works

1. **Demonstrate.** `domproof baseline 'computer vision'` uses the hand-written path without PostgreSQL. `teach` records the same successful actions, compiles typed slots, then checks another input in a fresh browser before publishing. The trace covers open, click, fill, Enter, verification and extraction. It records runner actions, not arbitrary mouse activity.
2. **Replay.** The [GitHub JSON](docs/stage1/workflow.json) accepts six specific operations in order. PyPI and Wikipedia use the same interpreter with three operations for direct lookup, verification and extraction. `replay` loads the latest version or a pinned `--version 1`. It checks the search URL, query, heading and each repository name/link pair. Result order can change. The runner stops on access challenges, rate limits, ambiguous controls or an unverified destination.
3. **Route.** `ask` handles English commands about GitHub repositories. Local schema-constrained extraction and input checks restrict the query and result count to one through five. Supply a public topic. Unsupported or incomplete requests return an error and a suggested next step.
4. **Repair.** Resolve the scoped textbox by label and known aliases. On a miss, `--repair local` permits one model suggestion from a short list of visible textbox labels. Changes require a checked destination, valid result links, explicit acceptance of the proposed label, a second replay and a current parent version. `history` lists immutable versions. Rollback appends a copy.

## Reproduce a repair offline

The lab uses synthetic pages intercepted entirely in Playwright. The fixture deliberately renames a search field and adds an unrelated user-search control. GitHub's workflow history is separate.

```bash
domproof teach 'demo' --site lab
domproof replay 'robotics' --site lab --case rename --repair local
# Inspect the diff and accept only the expected label.
domproof replay 'robotics' --site lab --case rename --repair local --accept-label 'Search repositories'
domproof replay 'compilers' --site lab --case rename
domproof history --site lab
domproof rollback 1 --site lab
```

Use the relevant earlier version from history for rollback. Try `--case duplicate`, `--case challenge` or `--case 503` to see deliberate stops. With the repaired version selected, `--case wrong` sends the search to the wrong result type. No failure should publish a patch.

## Constrained discovery experiment

`domproof discover --provider local` asks Qwen to choose one of two synthetic fields and order five actions after the browser opens the lab. The runner checks the returned sequence before acting. It compiles, rehearses and saves only a verified plan. Replay with `domproof replay demo --site lab --case rename`.

The opt-in `--provider gemini` adapter uses [Google's generateContent interface](https://aistudio.google.com/api-reference/generate-content). Only a fixed task and two synthetic labels are sent. No credentials are read from a file. Set the following environment variables only for a deliberate paid test.

| Variable | Meaning |
|---|---|
| `GEMINI_API_KEY` | Provider key, supplied privately in the environment |
| `DOMPROOF_GEMINI_MODEL` | Model ID supporting JSON responses |
| `DOMPROOF_GEMINI_CALL_CEILING_USD` | Operator's conservative maximum price for the bounded call |
| `DOMPROOF_CLOUD_BUDGET_USD` | Allowed amount for this invocation |

The adapter refuses missing or over-budget estimates, sends at most one request and caps generated tokens at 256. It relies on your price estimate and cannot enforce provider billing. The cloud path was tested with an HTTP mock only. The local path ran with real Qwen. Neither model has access to arbitrary browser commands.

## Verification

```bash
python -m pytest -q
DOMPROOF_TEST_DB=1 python -m pytest -q
python tests/check_router.py
python tests/check_live.py
ruff check domproof tests
```

The default test suite uses real browser contexts with offline pages. Database tests use a temporary schema and need permission to create it. The router check uses local Ollama and refreshes the [20-prompt report](docs/stage1/routing.json). The last Python script sends six public searches to GitHub and prints a report. Respect site access restrictions and stop if challenged.

| Check | Evidence from the development run |
|---|---|
| Live GitHub | [Teaching run](docs/stage1/teach.json), [plain-English search](docs/stage1/ask.json), [six replays](docs/stage1/replays.json) |
| Routing | 10/10 valid requests extracted correctly, 5/5 incomplete and 5/5 unsupported requests stopped. This measures the combined rules and local model on a small fixed set. |
| Local discovery | [Qwen chose and executed a checked plan](docs/stage1/local-discovery.json). Invalid ordering is covered by a regression test. |
| Verified repair | [Accepted change](docs/stage1/repair.json), [model-free replay](docs/stage1/repaired-replay.json), [version history and rollback](docs/stage1/history.json) |
| Release benchmark | [60 scenario seeds](benchmarks/holdout.json) and [scored regression results](docs/stage4/score.json). |

## Boundaries

Use public, non-sensitive search terms. GitHub sees the search string. Terminal output, shell history and optional recordings can contain the query. The local run log in `.domproof/runs.jsonl` omits raw prompts, results and page data. Input filters reject common credential patterns but cannot detect every secret. Browser sessions are temporary. External websites are read-only. Only the local simulation can issue a receipt. Arbitrary site discovery and personal account login are outside this release.
