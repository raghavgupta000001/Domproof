# Public workflow monitoring

[Recorded job lookup](jobs.png) · [Desktop insights](insights.png) · [Mobile insights](mobile.png) · [Run records](runs.json) · [Metrics](insights.json) · [Selector checks](locators.json)

## Live checks on 29 December 2026

Three reads completed in a fresh dashboard workspace. Each went through the API, PostgreSQL, Redis and a Playwright worker. No model calls were needed. The sites and inputs were chosen for this walkthrough. This short session cannot establish long term reliability or a live recovery rate.

| Input | Observed output | Creation to completion |
|---|---|---:|
| Python Job Board, `intern` | [Software Developer Intern (Python / Full-Stack)](https://www.python.org/jobs/8228/) | 3.00 s |
| PyPI, `fastapi` | fastapi 0.170.1 | 1.60 s |
| Same PyPI query, one time schedule | fastapi 0.170.1 | 0.96 s |

The extension was loaded into a temporary Chromium profile. The headless check passed the address of the loaded Python.org page directly to the extension parser and saved the lookup. It clicked the saved entry in the real popup, verified that opening the draft submitted nothing, edited the input in the dashboard, and checked the returned title and URL against the source page. It did not exercise a manual click on Chrome's toolbar permission prompt. The first PyPI result matched the public JSON API. The scheduled one matched the first result. The change feed correctly remained empty.

A separate [selector comparison](locators.json) ran primary and alternate strategies on unmodified pages in fresh browser contexts. Both read the same two Python.org jobs. The PyPI primary selector returned requests 2.34.2. The initial alternate selector stopped with `AMBIGUOUS_CONTROL`. A subsequent HTTP inspection returned a client challenge, so we stopped further requests to PyPI. The revised alternate checks the normalized package and version across visible level one headings. Only local regression tests have checked the revision so far. No selector failures were induced on live websites.

## Save a search

1. [Start the stack](../../README.md#docker). Download the [recorder archive](http://127.0.0.1:8097/tour/domproof-recorder.zip) from the running stack and extract it, or use the repository's [extension folder](../../extension).
2. In `chrome://extensions`, enable Developer mode, choose **Load unpacked**, and select the folder containing `manifest.json`.
3. Open a PyPI project, a GitHub repository search, the first Python.org jobs page, or an English Wikipedia full text search. Click **Save and review** in the extension. You can also start recording before a search, then reopen the popup on the same tab and origin to finish.
4. Review the public input in Domproof. Choose **Start run**, or select **Schedule for later** and set the first run and interval. To monitor internships, enter `intern` in the job title field. To see the most recent entries, use `latest`. This reads up to five matching titles on the first page. No application is submitted.
5. Inspect **Insights** for changes and **Runs** for the step timeline. **Run again** and **Schedule lookup** reopen a typed public lookup for review. Cancel future occurrences in **Schedules**.

The recorder reads the active URL when opened and stores up to 30 site and input pairs in local extension storage. It never injects a script into a website. It captures a supported lookup, without recording arbitrary clicks, authentication or form input. The local handoff uses a URL fragment that the dashboard clears. The public input may remain in browser history. Remove a saved entry in the popup to delete it from extension storage. PostgreSQL retains submitted inputs and results independently. Review every draft, including links from other people.

## How changes and repairs work

The server compares successful typed reads with identical site, query and result limit within 14 days in the current workspace. It ignores failures, natural language prompts and pure reordering. A new package version appears as a removal and an addition. A job can leave the top five without being filled. The most recent 30 changes link back to the previous and current runs. Selection uses all matching runs in the window, independent of the 100 row run list.

GitHub checks both textbox and searchbox roles. For an unknown label, local inference is opt in. PyPI and the job board can use a structural alternative when a class disappears. The worker must verify a nonempty result, then repeat in an isolated browser without inference. A proposed change shows up in the run details. **Save as v2** or a later version is an explicit decision. Ambiguous or inconsistent results stop the run. Roll back from **Workflows → Version history**.

## Optional cloud fallback

The ordinary stack has no provider key. To enable the worker adapter, supply the four [Gemini settings](../development.md#constrained-discovery-experiment) privately in `.env.gemini`, then run the following from the project root on Linux.

```bash
docker compose -f compose.yaml -f compose.linux.yaml -f compose.cloud.yaml up -d --build --wait
```

For one typed GitHub run, enable local repair and choose **Gemini assistance**. Leave it **Off** for normal runs. Select the fallback option to call Gemini only if the local model abstains or is unavailable. Select confirmation to check a known selector with Gemini before searching. Schedules and MCP calls cannot request cloud assistance.

The worker sends predefined keywords derived from visible labels. It excludes the actual query, raw labels, page markup and screenshots from the Gemini request. The proposed index must agree with a unique eligible repository field. The browser verifies the destination and repeats the read before proposing any changed selector.

The database records one reservation per run before sending. Concurrent workers share a cumulative budget across that database, including failed attempts. Retrying a run cannot reserve a second call. The reservation is an operator supplied estimate. Actual provider charges are unknown. CLI experiments have a separate budget. The [separate live Gemini check](gemini/README.md) includes one timeout and one successful confirmation. Neither is included in the three original workflow runs above.

## Optional monitoring

```bash
python3 deploy/monitoring/setup.py
docker compose -f compose.yaml -f compose.linux.yaml -f compose.monitor.yaml up -d --build --wait
```

Open [Grafana](http://127.0.0.1:3097) or [Prometheus targets](http://127.0.0.1:9097/targets). Keep these ports local. Grafana provides anonymous viewer access on this workstation. Secrets are generated in `.domproof/monitor`. The metrics endpoint requires a bearer token. The dashboards aggregate all local workspaces by site, excluding lab and booking simulations. They omit query strings, result content, account identifiers and trace IDs. Use the same Compose file list when stopping services. Add `-f compose.cloud.yaml` to the monitoring command to enable both options together.

Queue p95 is time to the first worker claim. Total p95 includes queue time for successful runs. Completion uses completed and failed reads. Model activity represents recorded requests, and repair counts represent verified proposals regardless of whether they were saved. These are rolling gauges. The API emits OpenTelemetry timings linked by trace ID.

## Reproduce

Run the following only for deliberate live checks. Respect access challenges, rate limits and site restrictions. The job listings and versions can change. The scripts save new observations under `.domproof` and leave the original evidence alone.

```bash
python -m playwright install chromium
python -m benchmarks.watch
python -m benchmarks.locators
```

The first script uses Playwright Chromium or the executable in `DOMPROOF_CHROMIUM_PATH`. The second uses the project's usual Chrome channel. It exits with a failure if either comparison is inconclusive.

To build the standalone tour without exposing the dashboard or database, run `python3 deploy/build_tour.py dist/tour`. The generated folder includes the video, recorded data, screenshots and recorder ZIP. It can be served from any static file server.
