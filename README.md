# Domproof

**Teach a search once. Replay it with new inputs and zero model calls.**

Domproof saves the steps of a successful search on a supported website. Each replay opens the site in a fresh browser session, runs those steps with your inputs and checks the results. You can search GitHub for Python task queues today and Rust databases tomorrow using the same workflow.

You can also schedule a search and see what changed between runs. Domproof runs locally without an API key.

![Teach a GitHub search, replay it, repair a lab field and inspect model usage](docs/replay/teach.gif)

The [72-second recording](docs/replay/teach.mp4) shows live GitHub and PyPI lookups. The renamed field is a controlled example in the repair lab.

> **Preview from source.** Use the latest code on `main` for dashboard teaching and the new analytics. The published Ubuntu package v1.1.0 predates these changes.

## Run locally

Choose one installation below. Both use port 8097.

### Docker

With Git and Docker Compose installed, run

```bash
git clone https://github.com/raghavgupta000001/Domproof.git
cd Domproof
docker compose up -d --build --wait
```

Open [127.0.0.1:8097](http://127.0.0.1:8097). To stop Domproof, run `docker compose down` in the same folder.

### Ubuntu 24.04 (amd64)

[Download the installer](https://github.com/raghavgupta000001/Domproof/releases/latest/download/install-source.sh) and review it. The script adds Domproof’s signed APT repository and installs the package. From your download folder, run

```bash
bash install-source.sh FE3F3FCA6328346C30DE3F809ECF3B4BA1FD9836
domproof setup
domproof open
```

The first setup downloads Chromium and Python dependencies. After that, just run `domproof open`.

## Try your first check

1. Click **New run** and choose **PyPI package**.
2. Enter `requests` and click **Start run** to see the published version and its source.
3. Under **Schedules**, choose **New schedule** and set **Repeat** to **Every 24 hours** for the same package. Open **Insights** to compare results after the next run.

## How Domproof saves tokens

Domproof stores the procedure and fetches fresh results every time. Playwright can execute the steps directly, so it can skip asking a model to plan each lookup.

In a [live comparison across four websites](docs/replay/benchmark.md), saved workflows completed **8 of 8 lookups**. A local Qwen planner completed **6 of 8**. Two GitHub plans failed validation.

| Same six results | Fresh plan per lookup | Saved workflow |
| --- | ---: | ---: |
| Model calls | 6 | 0 |
| Planning tokens | 599 | 0 |
| Mean lookup time | 11.68 s | 2.41 s |

The comparison excludes the initial 13.93 seconds to teach and verify those three workflows. Neither method used a paid API.

### Teach a search in the dashboard

1. On **Overview**, click **Teach workflow**. Choose **GitHub repositories** and enter `task queues language:Python`.
2. Click **Record and verify**. Domproof runs that search, then tests the compiled steps with another input in a fresh browser.
3. Inspect the steps and click **Save as v2** in a new workspace. This changes the default workflow for that site. Existing queued runs keep their original version.
4. Start a **New run** for `databases language:Rust`. Check **Telemetry** for model calls and tokens. **Insights** summarizes the last 14 days of public runs.

Teaching records Domproof’s supported lookup actions. It cannot record arbitrary clicks on other sites.

<details>
<summary>Try the same example from the CLI</summary>

Follow the [CLI setup](docs/development.md#set-up-a-fresh-checkout) first. The CLI and dashboard keep separate workflow histories.

```bash
domproof teach 'artificial intelligence language:Python'
domproof show
domproof replay 'task queues language:Python' --limit 1
domproof replay 'databases language:Rust' --limit 2
```

</details>

### From actions to a reusable workflow

1. **Record.** Playwright runs the supported GitHub search and records each action, its input and the result checks.
2. **Compile.** Domproof checks the trace against the allowed steps. It turns the search text and result count into two parameters, `$query` and `$limit`.
3. **Verify and save.** Before saving a version in PostgreSQL, Domproof runs the workflow again with different inputs and no model. The rehearsal must return results and reproduce the same plan.
4. **Replay.** Playwright loads the saved steps, fills in the new inputs and checks the search destination and repository links. With a typed query and a matching search field, replay uses zero AI tokens.

The [saved GitHub workflow](docs/replay/workflow.json) has six steps.

```text
Open GitHub search → Click the search field → Fill $query
Press Enter → Verify $query → Extract up to $limit repositories
```

### What happens on a scheduled run?

The API pins each dashboard run to a workflow version in PostgreSQL. Redis Streams carries the job ID to a worker, which loads that version and runs it in a fresh Playwright browser context. A later edit cannot change a queued run. The dashboard streams progress over WebSockets and compares the new results with earlier runs.

### When does AI run?

Teaching a supported GitHub search also works without AI. You can opt into model assistance for plain-English requests, field confirmation or repair.

If the saved label and known alternatives fail, local repair gives Ollama up to eight visible field labels to choose from. Gemini can act as an optional fallback. Domproof tests the proposed change with another input and asks for approval before saving a new version. Future runs can then match the corrected label directly.

| Recorded run | Model usage |
| --- | --- |
| [Six live GitHub searches](docs/replay/replays.json) using workflow v1 | All six matched the saved field exactly. No model calls. |
| [Live job search and two PyPI checks](docs/watch/runs.json), including a scheduled run | Zero local or cloud calls across all three runs. |
| [Optional Gemini field confirmation](docs/watch/gemini/README.md) on GitHub | One successful call used 153 input and 6 output tokens. |
| [Renamed field](docs/replay/repair.json) in the local test lab | One local call to repair it. The [next replay](docs/replay/repaired-replay.json) used zero. |

The separate Gemini check used a cloud API. Insights shows the reserved budget separately from measured tokens and estimated planning tokens avoided.

## What you can do

- **Track changes.** Follow job listings, GitHub repositories and PyPI releases. You can also look up Indian Railways trains and search English Wikipedia.
- **Save searches in Chrome.** The [Chrome extension](https://github.com/raghavgupta000001/Domproof/releases/latest/download/domproof-recorder.zip) can check GitHub and PyPI daily while Chrome is running. It works on its own or with the dashboard.
- **Inspect a run.** Follow each step in the dashboard, review a proposed repair or restore an earlier workflow version.

Domproof only reads public pages. It stops on access challenges and rate limits. It cannot sign in or book tickets.

## Architecture

![How FastAPI, PostgreSQL, Redis and Playwright handle teaching, replay and repairs](docs/replay/architecture.svg)

The diagram follows the dashboard worker. Chrome can also check GitHub and PyPI directly. The CLI uses its own workflow history. A failed check or ambiguous match stops the run before a new version can be saved.

## Tech stack

| Component | Technology |
| --- | --- |
| Dashboard | React, TypeScript, Vite |
| API and live progress | Python, FastAPI, WebSockets |
| Browser automation | Playwright, Chromium |
| Run history and job queue | PostgreSQL, Redis Streams |
| Optional AI assistance | Ollama, Gemini |

[Installation and updates](docs/distribution.md) · [Live website tests](docs/live/README.md) · [Development guide](docs/development.md) · [Architecture](docs/release/ADR.md)
