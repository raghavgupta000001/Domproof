# Domproof

Domproof runs a public web search on a schedule and shows what changed since the last run. Save a Python Job Board search for `intern`, run it again tomorrow, and check which listings appeared or disappeared.

[Watch the demo](docs/live/demo.mp4) · [Chrome recorder](docs/watch/README.md#save-a-search) · [Live test results](docs/live/README.md)

![The Python Job Board search and its Playwright run history](docs/watch/jobs.png)

## Run locally

With Docker Compose installed, run this from the repository root.

```bash
docker compose up -d --build --wait
```

Open [the dashboard](http://127.0.0.1:8097/), choose **PyPI package**, and enter `requests`. Run the same lookup again and open **Insights** to compare the results. You can schedule the next check from **Schedules**. No API key is required.

Run `docker compose down` to stop the services. The database volume keeps your runs. Use the same browser profile to access them.

## What happens when a page changes?

A Playwright worker checks that it reached the expected page and that each result points to the right destination. For example, a GitHub repository search checks the repository name against its link. If the site serves a challenge or the worker finds two possible search fields, the run stops.

For supported label changes, an optional local model can suggest a replacement. Domproof checks the result and asks you to review the change before saving a new workflow version. You can [try a renamed search field locally](docs/development.md#reproduce-a-repair-offline).

## Supported sites

| Site | Example input |
| --- | --- |
| Python Job Board | `intern` |
| PyPI | `requests` |
| GitHub repositories | `task queues language:Python` |
| Indian Railways | `12951` |
| English Wikipedia | `Indian Railways` |

These are read-only lookups on public pages. Wikipedia rate-limited the [recorded test](docs/live/README.md). The train lookup uses Indian Railways. Domproof cannot book tickets or sign in to personal accounts.

## Under the hood

FastAPI stores each run and its workflow version in PostgreSQL. Redis Streams delivers the run ID to a worker. If the worker crashes, another worker can claim the expired job and repeat the read in a fresh browser. The React dashboard follows progress over WebSockets.

- [CLI setup, local models and tests](docs/development.md)
- [How the queue and browser workers fit together](docs/release/ADR.md)
- [Scheduling and change detection](docs/watch/README.md)
- [Worker load tests](docs/performance/README.md) and [repair benchmarks](docs/release/README.md)
- [Deployment and rollback](docs/release/OPERATIONS.md)
