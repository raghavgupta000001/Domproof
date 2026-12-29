# Domproof

**Record a public lookup, run it on a schedule and see what changed.**

[Product tour on localhost](http://127.0.0.1:8097/tour/) · [Watch the demo](docs/live/demo.mp4) · [Chrome recorder](docs/watch/README.md#save-a-search) · [Live results](docs/watch/README.md) · [Architecture](docs/stage4/ADR.md)

Domproof runs versioned browser workflows with Playwright, PostgreSQL and Redis Streams. Track job listings and package releases, inspect the evidence for a selector repair, and decide whether to save it. Normal typed replay requires no model. An optional local model can suggest a search field when a known label changes.

![A public internship lookup and its browser timeline](docs/watch/jobs.png)

## Launch

From this project directory on Linux, start the browser worker, React console, FastAPI, Redis and PostgreSQL with Docker Compose.

```bash
docker compose -f compose.yaml -f compose.linux.yaml up -d --build --wait
```

Open **http://127.0.0.1:8097** once the API is ready. The Linux override lets the worker reach the workstation's local Ollama service through host networking. For ordinary typed runs and the offline test scenarios, the portable command `docker compose up -d --build --wait` works on an isolated Compose network. That configuration expects Ollama to be reachable at `host.docker.internal` for model-assisted workflows. The dashboard requires no Gemini key. The [monitoring and cloud options](docs/watch/README.md#optional-monitoring) are disabled by default.

To stop this workspace while retaining data, use `docker compose -f compose.yaml -f compose.linux.yaml down`. The default database, queue and API ports are 55438, 55439 and 8097. Set `DOMPROOF_DB_PORT`, `DOMPROOF_REDIS_PORT` and `DOMPROOF_PORT` before startup to change the host bindings. The local CLI and smoke tests assume the defaults unless configured separately.

## Live results

[Gemini Helium confirmed the GitHub search field](docs/watch/gemini/README.md) in a live run after an earlier request timed out. The successful response took 49.64 seconds and used 159 tokens. Both returned repository names matched the GitHub API. Gemini is off by default. Use the [worker setup](docs/watch/README.md#optional-cloud-fallback) for optional confirmation or fallback.

The [latest walkthrough](docs/watch/README.md) recorded a Python.org internship search and two PyPI reads, including a scheduled recheck. All three returned results without model calls. Both job board selectors agreed. The original alternate PyPI selector stopped, and the revised selector still needs a fresh live check.

In the earlier test, seven of eight public lookups verified on 29 December 2026 IST. Wikipedia returned HTTP 429. A separate IRCTC connection attempt failed before the search page opened. See the [website-by-website evidence](docs/live/README.md) and [run history](docs/live/runs.png).

## Workload controls

- **Insights** compares repeated public lookups, shows additions and removals, and reports queue and completion times over 14 days.
- **Schedules** supports one-time and recurring reads, with cancellation and per-workspace throttling.
- **Workflows → Connect MCP client** issues a revocable, 24-hour token. Approval remains in the dashboard.
- **Overview** counts live website runs from this workspace's latest 100 submissions. Development fixtures remain separate under Workflows and Runs.
- **Deployment** supports a local Compose stack and an optional [Helm chart](deploy/worker).

[API documentation](http://127.0.0.1:8097/docs) · [Architecture](docs/stage4/ADR.md) · [Rollback](docs/stage4/OPERATIONS.md) · [Résumé entry](docs/resume-entry.tex)

## Try these workflows

| Workflow | Example | What it checks |
|---|---|---|
| Indian Railways | Find train 12951 | One visible result matching the exact five-digit train number |
| Python Job Board | Find Python jobs for intern | Public job titles and unique Python.org listing links |
| GitHub repositories | Find three Python repos about task queues | Search destination, scope and repository links |
| PyPI package | Look up requests on PyPI | Package name, version and canonical project page |
| Wikipedia search | Search Wikipedia for Indian Railways | Experimental. The latest live request was rate-limited. |

## Durability and limits

- The API assigns an opaque browser session in an HTTP-only, same-site cookie. Each session has separate runs, approvals and version history. Clearing the cookie loses access to that workspace. PostgreSQL retains run data. This is a local pilot, without user enrollment or production access controls.
- Each new workspace receives built-in plans. Dashboard revisions are separate from CLI teaching history. Submitting a run pins its version. Reuse the same `Idempotency-Key` and payload to retrieve the same run. A different payload conflicts.
- PostgreSQL stores run state, step events and an outbox timestamp together. A dispatcher publishes run IDs to Redis Streams. Workers renew a 20-second lease. Expired jobs are reclaimed. Safe reads restart in a clean context after a crash. Browser tabs are never serialized.
- WebSocket events resume after the last sequence number. OpenTelemetry emits JSON span timings with one trace ID across API, queue and browser. Use `docker compose logs api worker` to correlate a run. Raw prompts and model keys are excluded from span output.
- Approval is single-use, expires in ten minutes and is bound to the original owner, workflow version and exact preview. A separate receipt transaction allows reconciliation after interruption. The guarantee applies only to the controlled local ledger.
- The dashboard is served from the API image. To rebuild locally outside Docker, run `(cd frontend && npm ci && npm run build) && python3 deploy/build_tour.py`. Run the API and worker from the project root using `python -m uvicorn domproof.api:app --port 8097` and `python -m domproof.worker` in separate terminals with the virtual environment active and only the database and Redis containers running.

## Live checks

After Python setup and full Compose startup, run `python -m benchmarks.live`. It uses Chrome and the running service. Check `.domproof/live-results/results.json` for successes and failures. For the recorded observations and verification rules, see [the live report](docs/live/README.md).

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

## Railway CLI

The first command records a lookup and checks it with a second number. The remaining commands use that saved version.

```bash
domproof teach 12002 --site rail
domproof replay 12951 --site rail
domproof ask 'Find train 22436'
```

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

The adapter refuses missing or over-budget estimates, sends at most one request and caps generated tokens at 256. It relies on your price estimate and cannot enforce provider billing. The CLI cloud generation path was tested with an HTTP mock. See the separate [worker fallback](docs/watch/README.md#optional-cloud-fallback) for its consent rules and accounting. The local path ran with real Qwen. Neither model has access to arbitrary browser commands.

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
| Indian Railways | [Train lookup and changed inputs](docs/live/README.md) |
| Live dashboard | [Search results and failures](docs/live/runs.png) |

## Boundaries

Use public, non-sensitive search terms. Each website receives its public lookup. Job title filters run locally. Terminal output, shell history and optional recordings can contain the query. The local run log in `.domproof/runs.jsonl` omits raw prompts, results and page data. Input filters reject common credential patterns but cannot detect every secret. Browser sessions are temporary. External websites are read-only. Only the local simulation can issue a receipt. Arbitrary site discovery and personal account login are outside this release.

## GitHub Actions

[Checks](.github/workflows/ci.yml) run on pull requests, pushes to main and manual dispatch. They check Python formatting, run the browser and database tests with PostgreSQL and Redis, check the recorder and package the product tour, verify the dashboard build, then exercise the API and worker images together. The automated checks use local fixtures and require no model credentials. Live website checks stay opt-in.

Run the image check locally with `bash .github/check-images.sh`. Docker Compose uses a temporary project and host ports 58197, 58438 and 58439. It removes its containers and test database when finished.

[Delivery](.github/workflows/release.yml) runs on a new three-part version tag like `v1.0.0`. The tag must match the package version in `pyproject.toml`. After the checks pass, the release job builds and tests both images before pushing those same images to GitHub Container Registry. The repository must allow Actions to write packages. The built-in GitHub token supplies registry access.

The image names are `ghcr.io/owner/repository-api` and `ghcr.io/owner/repository-worker`, each tagged with the package version and full commit SHA prefixed by `sha-`. Deployment to a running host remains a separate operation. See [the rollback guide](docs/stage4/OPERATIONS.md) before upgrading a stack.
