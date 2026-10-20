# Domproof

**Stage 1 · A browser workflow compiler for public GitHub repository searches**

Teach one supported search, replace its query and result limit, and run it against fresh browser content. The current command-line build supports GitHub and an offline test site. The browser has no account session. A small local model can translate English requests or propose a replacement for a missing search field.

[Live Chrome recording](docs/stage1/github.webm) · [Results from five changed queries and an empty search](docs/stage1/replays.json) · [Build roadmap](ROADMAP.md)

## Try the installed workspace

From the project directory, the virtual environment and GitHub workflow v1 are already set up on the development machine. Start the local database if needed.

```bash
docker compose up -d --wait db
.venv/bin/domproof replay 'task queues language:Python' --limit 3
.venv/bin/domproof ask 'Find five Python repositories related to artificial intelligence on GitHub' --headed
```

The first command after setup is model-free. The second uses the local Ollama service. Leave off `--headed` on a machine without a display. Output is JSON. For a video, add `--record demo.webm` with a new filename.

## Set up a fresh checkout

Use Python 3.11+, Google Chrome and Docker Compose. The following commands assume Bash.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python -m playwright install ffmpeg
docker compose up -d --wait db
domproof init
domproof teach 'artificial intelligence language:Python'
domproof show
domproof replay 'databases language:Rust' --limit 2
```

For Playwright's bundled browser, install Chromium with `python -m playwright install chromium` and set `export DOMPROOF_BROWSER=chromium`. The default database is a local development instance on 127.0.0.1 port 55438. Set `DOMPROOF_DB_PASSWORD` before first initialization to override the development password, or set `DOMPROOF_DATABASE_URL` to use a separate database. Stop this Compose service with `docker compose stop db`. The named volume retains workflows.

For natural language, discovery or model-assisted repairs, start local Ollama with `qwen2.5:3b` available at 127.0.0.1 port 11434. Set `DOMPROOF_MODEL` to select another installed local model. Typed replay and deterministic tests work without Ollama.

## How it works

1. **Demonstrate.** `domproof baseline 'computer vision'` uses the hand-written path without PostgreSQL. `teach` records the same successful actions, compiles typed slots, then checks another input in a fresh browser before publishing. The trace covers open, click, fill, Enter, verification and extraction. It records runner actions, not arbitrary mouse activity.
2. **Replay.** The [compiled JSON](docs/stage1/workflow.json) accepts only the six supported operations in order. `replay` loads the latest version or a pinned `--version 1`. It checks the search URL, query, heading and each repository name/link pair. Result order can change. The runner stops on access challenges, rate limits, ambiguous controls or an unverified destination.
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
| Later benchmark | [60 reserved scenario seeds](benchmarks/holdout.json). The full fault benchmark and user pilot are future work. |

## Boundaries

Use public, non-sensitive search terms. GitHub sees the search string. Terminal output, shell history and optional recordings can contain the query. The local run log in `.domproof/runs.jsonl` omits raw prompts, results and page data. Input filters reject common credential patterns but cannot detect every secret. Browser sessions are temporary. This build has no login, write operations, arbitrary site discovery, dashboard or background workers.
