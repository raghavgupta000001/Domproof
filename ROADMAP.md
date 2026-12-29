# Domproof build roadmap

**From a live browser task to a tested release**

Start with a task you can use on an everyday website. Teach it once, change the inputs and verify that replay returns fresh results. Add a small test page only when you need to reproduce a failure safely.

> **Stage 4 · v1.0 local release.** [View the measured results](docs/stage4/README.md), [watch the demo](docs/stage4/demo.mp4) or [launch the dashboard](README.md). The participant pilot was skipped. Independent reproduction and a live cloud comparison remain unverified.

> **After v1.0 · Public workflow monitoring.** The [recorder and live checks](docs/watch/README.md) cover Python.org job searches and scheduled PyPI reads. The dashboard includes a 14 day reporting window. Longer term observations and live recovery after a real site redesign remain open.

## Release milestones

| When | Deliverable | What you should be able to show |
|---|---|---|
| Week 1 | First live workflow | A browser performs a search and returns verified results. |
| Week 2 | Reusable workflow | Change the query without changing code. |
| Week 5 | Working MVP · v0.1 | Give a command, replay a saved task and inspect a verified repair. |
| Week 8 | Pilot build · v0.5 | Observe queued runs, inspect changes and approve a simulated submission. |
| Week 10 | Core release · v1.0 | Reproduce the benchmark and run a one-minute demo. |
| Weeks 12–14 | Extended release | Include both optional phases if their experiments justify the added complexity. |

**Planning assumption.** One developer working 20 focused hours per week. Each core phase has 16 hours for tasks and four for tests, integration and fixes. The ten core phases total about 200 hours. Optional Phases 9 and 10 add 20–40 hours each. If included before release, they move Phases 11 and 12 back accordingly. At ten hours a week, double the calendar estimates.

## First two hours

1. Choose a permitted public workflow. The proposed first task is GitHub repository search. Use a Wikipedia article lookup if the first task is unavailable.
2. Manually run a query and write down the expected fields, the valid empty state and the conditions that should stop a run.
3. Launch a fresh Playwright browser context, perform one search and save the visible names and URLs. Compare the output with the browser.

**Which plan to follow.** This roadmap replaces the build order in the [original engineering proposal](DOMPROOF_PLAN.md). Keep its architecture and failure examples as references. Use a live site for daily tasks, local test pages for faults and an authorized account for any private pilot.

---

## Teach the browser a real task

### 01 · Run the first live workflow

**Week 1 · 20 hours** — Build a small Python command that opens a browser and returns up to five repository names and links for a search.

- [x] Set up Python, async Playwright, configuration, tests and a redacted run log. Restrict navigation to the selected site and use a fresh browser context.
- [x] Start with “Find Python projects about task queues.” Verify the active query, result type and destination links. Do not rely on a fixed ranking.

**Pass when** three distinct queries match manual checks, an empty result is handled and an access challenge stops the run. Save a short recording and sample JSON.

### 02 · Record, compile and replay

**Week 2 · 20 hours** — Turn the working script into a reusable workflow.

- [x] Capture successful navigation, input, click, extraction and assertion steps. Map query and result limit to typed parameters. Validate the JSON with Pydantic.
- [x] Save immutable workflow versions in PostgreSQL. Reject raw code, unexpected origins and unresolved inputs. Keep the hand-written script as the baseline.

**Pass when** five unseen inputs replay without editing the trace or calling a model. Verify that the browser reads fresh page content and rejects an invalid plan.

### 03 · Add natural language and discovery

**Week 3 · 20 hours** — Ask for a different topic in plain English.

- [x] Use local Ollama to extract typed inputs. Ask for missing fields. An unsupported request should offer a teaching flow without automatically sending it to a cloud provider.
- [x] Implement bounded discovery, validate its trace with the same compiler, and retain manual teaching. Ran the local planner on synthetic data and tested the Gemini adapter with simulated responses.
- [ ] Optional live Gemini trial on synthetic labels with a configured model, provider key and budget.

**Pass when** at least nine of ten valid prompts produce correct inputs. All five incomplete and five unsupported prompts must pause. Label cloud discovery untested if only the manual path ran.

### 04 · Repair a changed page safely

**Week 4 · 20 hours** — Introduce small local fixtures for controlled failures.

- [x] Reuse the [existing probe](docs/feasibility/probe.py). Test renamed controls, duplicate matches and wrong destinations. Reserve the final 60 benchmark cases before tuning.
- [x] Try scoped locators and aliases first. Let Qwen suggest a reversible action on a miss. Verify the resulting fields. Keep a reviewable patch and support rollback.

**Pass when** a valid repair replays with the model disabled, a wrong destination is rejected, an ambiguous target stops and a network error produces no patch.

---

## Turn the prototype into a usable service

### 05 · Ship the first working MVP

**Week 5 · 20 hours** — Make the system usable without editing Python.

- [x] Add FastAPI endpoints for workflows, runs and results. Provide a small form, step timeline and a visible count of model calls. Package the API, browser and database with Docker Compose.
- [x] Teach a second read-only task, using PyPI package versions. Reuse the same interpreter. Test routing between the two tasks and handle unknown requests.

**Pass when** a fresh checkout runs a real query, replays with different inputs and demonstrates a local repair. Document any second-site limitation. Tag the verified scope as v0.1.

### 06 · Make jobs survive restarts

**Week 6 · 20 hours** — Disconnecting the dashboard should leave a durable run record.

- [x] Add Redis Streams and a worker. Store the pinned workflow version, run state and checkpoints in PostgreSQL. Publish work from a transactional outbox.
- [x] Implement idempotency keys, expiring worker leases, stale-job recovery, bounded read retries and a terminal failure state. Acknowledge only after persisting progress.

**Pass when** a worker killed during a read resumes safely, a duplicate request returns the original run and a stale worker cannot overwrite the new result.

### 07 · Protect sessions and require approval

**Week 7 · 20 hours** — Add an authorized private read or a synthetic equivalent.

- [x] Trial a personal timetable or attendance summary if authorized. Keep login and MFA manual. Separate sessions by owner and exclude secrets, private pages and screenshots from model calls and logs.
- [x] Build a local booking form, receipt ledger and fault tests. Bind approval to the user, exact request, version and expiry. If the outcome of a write is unknown, reconcile or stop.

**Pass when** two test accounts stay isolated, denied or changed requests never submit and a crash after a mock submission leaves exactly one receipt. Keep external workflows read-only.

### 08 · Add the dashboard and tracing

**Week 8 · 20 hours** — Give an operator enough information to explain a failure.

- [x] Build a React and TypeScript run view with live events, approvals, selector changes and rollback. Reconnect using persisted events after a dropped WebSocket.
- [x] Correlate API, queue and browser events with one trace ID. Capture latency, tokens, estimated cost, retries and repair outcomes. Automate the benchmark runs and prepare the pilot.

**Pass when** another person can follow a failed run, identify the cause and inspect the change without reading worker logs. Tag the pilot build as v0.5.

---

## Decide what to extend, then release

### 09 · Test cloud and visual repair

**Optional · 20–40 hours** — Start only if local repair leaves meaningful failures.

- [x] Implement a sanitized synthetic DOM and numbered, masked screenshot fallback with attempt and budget limits. Verified the adapters with simulated responses.
- [x] Evaluate local labels and captions on a paired synthetic set with independent checks and model-free rehearsal. Captions recovered both DOM cases. Both canvas-only cases remained unresolved.
- [ ] Measure live cloud and local vision recoveries, latency and provider spend before enabling either tier by default. The synthetic experiment stays opt-in.

**Keep when** an added tier recovers correct outcomes the previous tier missed without introducing unsafe actions. Report the extra latency and spend, even if the experiment fails.

### 10 · Integrate and scale where needed

**Optional · 20–40 hours** — Pick the work justified by observed use or load.

- [x] For external clients, expose approved typed workflows through MCP with the same identity and approval checks. For recurring jobs, add scheduling, rate limits and cancellation.
- [x] Measure queue wait, throughput and peak memory at one, two and four contexts. If backlog persists, test worker recycling and a Helm deployment with queue-driven scaling on a local cluster.

**Keep when** each chosen addition passes its test. Verify that MCP cannot bypass approval, cancelled jobs stay cancelled and scaling preserves correctness. Record skipped features explicitly.

### 11 · Run the benchmark

**Core week 9 · 20 hours** — Use the pilot build or the tested extensions.

- [x] Freeze the build. Run the [60-case local benchmark](DOMPROOF_PLAN.md#how-to-prove-it-works) against hand-written Playwright, compiled replay and verified repair. The [first attempt and post-fix runs](docs/stage4/README.md) are reported separately. No fresh cloud baseline was run.
- **Skipped by request** · No participants were recruited and no pilot metrics were collected.

**Pass when** at least 43/46 tasks succeed, including all 22 clean or cosmetic cases. Require all 14 safe stops and zero wrong, unapproved or duplicate writes. Fix failures before tagging. Report any missing pilot or cloud evidence honestly.

### 12 · Package the release and portfolio

**Core week 10 · 20 hours** — Make the project reproducible for another developer.

- [x] Test a clean Compose install and an offline example. Complete the README, architecture decision record, limitations, benchmark report, rollback guide and release notes.
- [x] Record a 60-second demo with a live task, changed inputs, a controlled repair and a rejected wrong action. Update the [résumé entry](docs/resume-entry.tex) using measured results and working links.

**Finish when** a second person can reproduce the demo and checks from the tagged v1.0 release. Document which websites, tasks and modes were actually verified. Recheck the live workflows after site changes.
