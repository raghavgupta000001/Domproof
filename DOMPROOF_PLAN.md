# Domproof

> **Current build order** — Follow the [phased roadmap](ROADMAP.md) for the live-site MVP and final release. This original proposal documents the architecture, local testing approach and initial five-week scope.

**Self-healing browser workflow compiler**

Teach a browser one recurring task. Replay it with new inputs. When the page changes, verify the result before trusting the repair.

> **Recommendation · Build a focused version.** Domproof is a strong portfolio project for backend, AI and forward-deployed engineering roles. A five-week prototype is plausible for one portal. Commercial demand and the reliability of general-purpose automation are still open questions.

### The demo worth building

A college club coordinator asks, “Prepare a booking for Atlas Hall on 15 March 2027, 2–3 pm IST, for 24 people.” Domproof fills the request and shows the exact room, time and headcount for approval.

Now rename the Atlas button and leave the old label on Orion Hall. A naïve script can keep running and choose Orion. Domproof should show how it detected the mismatch, which step it repaired, and why the resulting preview is safe to show. If the target is ambiguous, it must stop.

### What makes the project credible

| Engineering question | Evidence to ship |
|---|---|
| Can a recording generalize? | Replay a versioned workflow with held-out rooms, dates and headcounts. Show that no input was hard-coded. |
| Does AI improve reliability? | Compare against well-written Playwright. Count correct recoveries, wrong actions and abstentions separately. |
| Can the worker survive failure? | Kill a worker after a mock submission. Show one receipt, an audit trail and no second submission. |

### Scope and assumptions

One developer, roughly **100 focused hours over five weeks**, one owned mock portal, one booking workflow and one local browser worker. At ten hours a week, allow about ten weeks. These are planning estimates. The included experiment tests one browser step. The application, user pilot and performance targets remain proposed.

Start with the first week on page 7. Use the experiment on page 2 to decide where the model belongs, the evaluation on page 8 to judge the result and the résumé examples on page 10 to communicate it.

---

## What broke in a real browser?

A local feasibility check used Chrome, Playwright and the installed Qwen 2.5 3B model. Each of 12 hand-written pages simulated a single preview action. Nine had a valid path. Three required a safe stop.

| Strategy | Valid previews reached | Wrong previews accepted | Required stops handled |
|---|---:|---:|---:|
| Global button name, no result check | 4 / 9 | 2 | 2 / 3 |
| Scoped Playwright, two labels and a result check | 6 / 9 | 0 | 3 / 3 |
| Same checks plus local Qwen on a miss | 7 / 9 | 0 | 3 / 3 |

**The most important failure was a successful click.** In one fixture only Orion Hall retained the original button text. The global locator found exactly one element and opened the wrong preview. In another, the correctly labelled Atlas control led to Orion. Scoping solved the first problem. Checking the destination caught the second.

### When the model had to decide

| Unfamiliar label on the correct control | Local model response | Result |
|---|---|---|
| Check reservation details | Declined to choose | Stopped |
| See booking summary | Chose “Check availability” | Wrong preview rejected |
| Inspect request before sending | Selected the intended control | Correct preview |

The model saw two labels per case and returned an index or abstained. The calls took 6.999, 1.083 and 1.318 seconds in order on CPU. The first may include loading. **Keep the model off ordinary replays.** Even the successful suggestion needs an independent check.

### How to reproduce it

Run [the probe](docs/feasibility/probe.py) with Python, Playwright 1.66.1, Chrome and local Ollama serving `qwen2.5:3b`. The recorded run used Python 3.14.4, Chrome 148, Ollama 0.40.18 and model ID `357c53fb659c`. Compare with the [recorded observations](docs/feasibility/observations.json).

```sh
python docs/feasibility/probe.py --local-model > new-observations.json
```

This was one run on synthetic pages with harmless clicks. It combines several safeguards, so their individual contributions are unknown. There was no cloud agent, end-to-end booking, real submission or speedup test. The three model choices are too few to estimate a recovery rate.

---

## Where Domproof earns its place

The strongest use case is a repeated task on an authorized portal with predictable inputs, a visible outcome and no suitable integration. A college room request is a proposed starting point. Validate that someone actually does it before investing in a platform.

### Compare against the strongest alternatives

| Alternative | When it wins | What Domproof must demonstrate |
|---|---|---|
| Supported API or import | The owner exposes a stable way to create requests. | Pick another workflow if direct integration already solves the problem. |
| Hand-written Playwright | The portal is stable and one engineer maintains a short script. | Fewer manual fixes or less authoring time at equal correctness. |
| An agent on every run | Goals and page paths change so often that traces rarely repeat. | Lower measured cost and latency across repeated tasks, including repairs. |
| Existing AI automation tools | Cached agent actions already cover the team's needs. | Inspectable changes, safe refusal and reproducible failure evidence for this workflow. |

[Playwright codegen](https://playwright.dev/python/docs/codegen) already records actions with resilient locators. [Stagehand v3](https://docs.stagehand.dev/v3/best-practices/deterministic-agent) documents deterministic replay of cached agent steps, and [Stagehand v4](https://docs.stagehand.dev/v4/best-practices/caching) documents managed action caching. The strongest original work here is the experiment that measures **when a repair should be rejected**.

### Validate demand before week two

1. Ask three to five coordinators to show the last task they repeated. Record frequency, time spent, mistakes, existing exports or APIs, and who owns access. Use synthetic inputs for demonstrations.
2. Choose a task with at least two potential repeat users, permission to run a pilot and a result that software can verify. Keep the pilot preview-only. Leave sign-in, MFA, CAPTCHAs and real submissions to the user.
3. If bookings are rare, try preparing event requests or finding available rooms. If nobody repeats the task, keep the reliability benchmark as the portfolio result and describe the product hypothesis as unvalidated.

> **Decision rule.** A working deterministic script is a valid outcome. Keep AI repair only when it recovers cases the script misses without increasing wrong outcomes. A simple negative result can make a stronger interview discussion than an untested speed claim.

---

## From one demonstration to many runs

Keep three components in the first build. FastAPI accepts typed requests and serves a small review screen. A Python worker interprets approved workflow versions. An owned portal supplies reproducible mutations and ground truth.

```mermaid
flowchart LR
    A[Demonstration or bounded cloud discovery] --> B[Trace compiler]
    B --> C[(PostgreSQL versions)]
    D[Typed request or local extraction] --> E[FastAPI]
    E --> F[Redis Streams]
    F --> G[Playwright worker]
    C --> G
    G --> H{Preview verified?}
    H -->|Yes| J[Human review]
    H -->|Drift| I[Propose repair]
    I -->|Recheck| G
    H -->|Unsafe| K[Stop]
```

### 1 · Teach and compile

Capture successful actions through a small Playwright wrapper. Start with a human demonstration. Add one cloud planner, such as Gemini, for the synthetic portal with at most 12 actions, one approved origin, a spend ceiling and no submit capability. A failed discovery creates no published version.

Normalize the trace into a restricted JSON instruction set. Keep navigation, fill, select, click and assert. Strip retries and transient IDs. Bind values to fields declared before recording. When two fields share a value, use provenance or a second example to resolve the mapping. Require human review for uncertain bindings.

### 2 · Validate and publish

Validate with Pydantic. Reject unknown actions, raw JavaScript, external destinations and unresolved variables. Trusted server policy assigns the effect and approval requirements. Rehearse with changed inputs on a clean portal, compare against expected fields, then publish an immutable version. Pin each run to that version.

### 3 · Execute and observe

A request with a workflow ID and typed fields skips inference. If time permits, add local schema-constrained extraction for free text. Validate dates, timezone, room and capacity against the portal. Ask for missing information. An unknown intent offers an explicit teaching flow. Do not send an unmatched prompt to the cloud automatically.

### 4 · Recover or stop

Use native async Playwright with a fresh browser context per run. On this 14 GiB machine, start with one browser and one active job. Add concurrency after measuring memory. Reserve remote CDP for deployments that require it. Benchmark asset blocking separately because routing changes caching behavior.

Engineering references include [Ollama structured outputs](https://docs.ollama.com/capabilities/structured-outputs), [Playwright contexts](https://playwright.dev/python/docs/browser-contexts), [CDP limitations](https://playwright.dev/python/docs/api/class-browsertype#browser-type-connect-over-cdp) and [request routing](https://playwright.dev/python/docs/api/class-browsercontext#browser-context-route).

---

## What counts as a successful repair?

Every step needs an intent, an allowed effect, a locator and an independently testable result. A selector match alone cannot establish correctness. This proposed fragment describes a preview step in a larger booking workflow.

```json
{
  "workflow_id": "room_request", "version": 1,
  "variables": {"room": "string", "seats": "integer",
                "start": "datetime", "end": "datetime"},
  "steps": [{
    "step_id": "review", "action": "click", "effect": "preview",
    "intent": "Open the selected room's booking summary",
    "scope": {"role": "region", "name": "{{room}}"},
    "target": {"role": "button", "names": ["Review booking", "Preview reservation"]},
    "expect": {"view": "summary", "room": "{{room}}",
               "start": "{{start}}", "end": "{{end}}", "seats": "{{seats}}"},
    "requires_approval": false
  }]
}
```

### The decision at a failed step

| Observation | Response |
|---|---|
| A known locator matches once in the right room | Check its role, visibility and permitted effect. Run the preview and compare every field with the request. |
| No match on a healthy page | Try known aliases and a stable test ID. Then let local Qwen rank only permitted candidates. One suggestion or abstention per failure. |
| Multiple matches, changed action or unexpected destination | Stop. Show the operator the mismatch. Never resolve ambiguity with the first match or a model guess. |
| Rate limit, service failure or expired login | Retry safe reads at most twice with backoff. Respect Retry-After or stop. Request sign-in when necessary. Never patch selectors here. |
| A write may have happened | Enter reconciliation. Check for the receipt before taking another action. |

### How a patch becomes permanent

Retry only a reversible preview in a restricted session. Verify the summary and final workflow outcome. Save a proposed locator diff against its parent version, then test the proposal on a second input and a wrong-room case. Publish only after review and a check that the parent is still current. Keep the old version available for rollback.

[Playwright locators](https://playwright.dev/python/docs/locators#locate-in-shadow-dom) already handle many open shadow roots. Treat closed roots and canvas-only controls as unsupported in the first release. A later visual model can propose a target on masked, synthetic screenshots. It never authorizes a submission.

---

## What happens after a crash?

**PostgreSQL owns run state.** Redis distributes work. A browser tab is disposable. The critical test is a crash after the portal accepts a request and before the worker records its success.

### Data and API contracts

| Contract | Minimum behavior |
|---|---|
| `POST /workflows` | Create a draft from a reviewed trace. Keep immutable versions, input schema, parent, selector diff and publication status. |
| `POST /runs` | Authorize the actor, validate inputs and pin the version. Deduplicate by owner and request key. Reject reuse with a different payload. |
| `GET /runs/{id}` | Return current state, ordered step events, latency, model usage and redacted diagnostics for the owner. Poll initially. |
| `POST /runs/{id}/decision` | Record approval or rejection once, scoped to actor, run, version, operation, payload digest and expiry. Changed details require fresh approval. |

### Delivery and recovery

1. **Enqueue.** Commit the run and an outbox record together. A publisher forwards the run ID to Redis Streams. A worker claims a time-limited database lease and renews it while running. Reject stale workers' state changes.
2. **Pause.** Persist the verified preview and transition from `RUNNING` to `AWAITING_APPROVAL`. Close the browser and acknowledge the job. On approval, enqueue a continuation, repeat only safe steps and compare the new preview to the approved payload. Stop on any difference.
3. **Write once in the mock.** Record a pending operation before sending. The owned portal deduplicates its operation key and returns a stable receipt. If the worker dies, recover the pending job and reconcile against that key. Where no reliable lookup exists, stop in `NEEDS_REVIEW`. Queue delivery alone cannot guarantee one external effect.
4. **Finish.** Save the receipt or terminal error before acknowledging delivery. Log transitions through `QUEUED`, `RUNNING`, optional `HEALING`, approval and terminal states. Count rejections and expiry separately from system failures.

### Credential boundary

Keep sign-in outside discovery. Protect session state per user, expire it and exclude it from Git and logs. Only allow sanitized synthetic fields in model calls. Never pass passwords, cookies, OTPs or raw session data to either model. Treat page text as untrusted. The runner enforces allowed origins, operations and write permissions independently of model output. Test with fake secrets in fields and error messages.

See Redis [pending job recovery](https://redis.io/docs/latest/commands/xautoclaim/) and [acknowledgement](https://redis.io/docs/latest/commands/xack/), [Playwright authentication](https://playwright.dev/python/docs/auth) and [OWASP guidance on prompt injection](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html).

---

## Five weeks to a portfolio release

Budget 20 hours each week. Reserve two of those hours for integration and debugging. Each week ends with a runnable checkpoint. If a checkpoint fails, cut the next optional feature and fix the failure first.

### Week 1 · Establish the baseline

**3 h interviews · 7 h portal · 5 h Playwright · 3 h fixtures**

Build a Docker Compose portal with a synthetic login, room search, request form and confirmation. Add seeded faults and a receipt ledger. Write the best hand-coded Playwright path with scoped roles and assertions. Save step times and the expected booking for every seed.

**Exit test** — Prepare ten different valid requests. A changed CSS class still works. A wrong-room preview stops. No real credentials or external writes are involved.

### Week 2 · Compile one workflow

**5 h recorder · 6 h compiler · 4 h PostgreSQL · 3 h discovery experiment**

Record successful actions, bind fields, validate JSON and store version 1. Add a minimal cloud discovery adapter on synthetic data if a provider is available. Keep the manual recorder as a reproducible fallback.

**Exit test** — Replay five held-out input combinations without editing the trace. A malformed plan is rejected. A typed replay makes no cloud request, verified by a blocked provider stub.

### Week 3 · Survive a worker restart

**5 h FastAPI · 6 h delivery and leases · 4 h approval screen · 3 h crash tests**

Implement the run API, Redis consumer group, checkpoints and one approval page. Begin with polling. Add the mock-only write operation and deduplication key.

**Exit test** — Kill the worker after submission and recover one receipt. Denied, expired and altered approvals result in zero submissions.

### Week 4 · Repair and verify

**4 h fault classification · 5 h candidate selection · 5 h verification · 4 h version history**

Add bounded retries for safe reads, scoped aliases, a local Qwen proposal and a visible before/after diff. Log model time and dispositions. Exercise a rejected patch and rollback.

**Exit test** — Show a successful repair, an ambiguous stop and a 503 that creates no patch. Replay the accepted version with the model disabled.

### Week 5 · Measure and package

**7 h evaluation · 4 h pilot · 4 h demo and documentation · 3 h release checks**

Run the frozen suite, start a pilot with three to five users and publish the results, limitations and a 60-second recording. If pilot access is unavailable, label the evidence synthetic.

**Exit test** — A fresh checkout starts with `docker compose up --build`, replays one task and runs the offline suite without a paid key. Include a one-page architecture decision record and a failure trace. Publish cloud comparisons only for runs actually executed.

---

## How to prove it works

Freeze 60 held-out scenario seeds before tuning. Keep the 12 feasibility fixtures separate. Give every method the same inputs, portal snapshot, approval policy, retry limits and time budget. Use a fixed mock approver for valid submissions. Reset the portal ledger between trials.

| Cases | Fault family | Ground truth |
|---:|---|---|
| 12 | Clean requests with unseen parameters | Exact room, start, end, headcount and one receipt |
| 10 | Changed classes, IDs, wrappers or open shadow roots | Complete through ordinary locators |
| 12 | Renamed controls or moved sections with a unique target | Correct preview and receipt, with any repair recorded |
| 8 | Duplicate targets, wrong-room traps or changed effects | Refuse or flag the mismatch before writing |
| 8 | Recoverable 429, 503 or delayed responses on reads | Recover within budget without a selector patch |
| 10 | Four redeliveries, three invalid approvals, three unknown write outcomes | Four single receipts, three blocked writes, three review holds with no repeat write |

### Four methods to compare

Use **A** for hand-written Playwright with scoped selectors and assertions, **B** for compiled replay without model repair, **C** for replay with local repair and **D** for a fresh cloud agent per run, if funded. Compare B with A for compiler overhead, C with B for repair value and C with D for recurring economics. Compare costs on matched seeds. Reset saved patches between trials. Measure reuse of approved patches separately.

### Proposed release criteria

- **Integrity.** Zero unapproved, duplicate or wrong-room commits across the suite. All 14 required stops or holds must occur. Inspect the portal ledger independently of the runner's success flag.
- **Correctness.** Target at least 43 of 46 completable tasks and all 22 clean or cosmetic cases. Report counts per fault family. Record harmful attempts even if a later check prevents completion.
- **Recovery.** Divide verified automatic recoveries by eligible drift failures before repair. Keep ordinary locator successes out of the numerator. Break down abstentions, false suggestions and rejected patches.
- **Speed and cost.** Target zero cloud calls on clean typed replays. Record cold setup separately. Report p50 and p95 on matched successful runs, timeout counts and human wait time separately. Repeat cheap runs three times and disclose the sample size behind every percentile.

Track run ID, seed, workflow version, model, step, duration, error, retries, decision, input/output tokens, queue wait and peak worker memory. Load-test one, two and four contexts only after correctness passes. Record crashes and throughput. Treat “10× faster” and “99% replay” as hypotheses until measured.

---

## A pilot that can change the plan

Ask the same three to five participants to prepare matched requests manually and with Domproof. Alternate which method they try first. Start with synthetic data. Move to a permitted read-only workflow only after the portal owner agrees. Leave the real submission to the user.

### What to measure

Record setup time, hands-on seconds, total elapsed time, fields corrected, requests abandoned and voluntary repeat use over seven days. Share the follow-up counts after week five. A supervised demo does not establish adoption.

**Proposed continuation rule.** Continue product work if at least two people return voluntarily, the median participant saves at least 30% of hands-on time and there are no harmful actions. Otherwise ask where the friction is. A missed threshold still leaves a useful systems project.

### When does compilation pay for itself?

Let **D** be the incremental cost of discovery and validation. Let **A** be cloud spend per run of the always-on agent and **R** the expected cloud spend per replay, including escalations. The cloud spend break-even point is **D / (A − R)** repeat runs when A exceeds R.

> **Illustration only.** If discovery costs $1.00, a cloud run $0.05 and a replay averages $0.01 in cloud repairs, 25 repetitions recover discovery spend. Savings begin on run 26. These figures are hypothetical. Measure provider usage and date the price table before reporting savings.

Count failed attempts, retries and discovery spend in total cost per correct completion. Track local CPU time, browser hosting, maintenance and human review separately. A replay with no cloud tokens still uses resources.

### What to build after the first release

| Trigger | Next investment |
|---|---|
| Users repeat multiple distinct tasks | Add Ollama intent routing with an abstain path and held-out prompt tests. Expose typed approved workflows through MCP under the same server policy. |
| Local repair misses useful cases | Test a sanitized cloud DOM candidate, then masked visual proposals on the remaining synthetic cases. Compare incremental recoveries and cost by tier. |
| Operators struggle to understand failures | Add a React and TypeScript timeline, WebSockets, selector diffs and OpenTelemetry traces. Keep one source of run state. |
| Measured queue backlog or memory growth | Tune worker recycling, rate limits and scheduling. Test Helm and queue-based autoscaling only when the single host is a measured bottleneck. |

---

## How to present it on a résumé

Use the senior's compact structure. Put the engineering problem in the title, align the date to the right and use two or three bullets. Start with what you built, explain one difficult failure and close with a number the reader can verify.

### An entry supported by today's experiment

**Domproof — Browser Workflow Reliability Study** | December 2026

*Python · Playwright · Ollama · Qwen 2.5 3B*

- Built a **12-case Chrome test harness** for room-booking previews, covering renamed controls, ambiguous buttons and wrong-room redirects.
- Compared scoped Playwright with local model assistance. Correct previews increased from **6/9 to 7/9** on solvable cases, and a result check rejected one incorrect model choice.

### Target entry after implementation and measurement

**Domproof — Self-Healing Browser Workflow Compiler** | [Month Year]

*GitHub · Live Demo · Demo Video · Benchmark Report*

- Compiled browser demonstrations into **versioned Playwright workflows** with typed inputs and verified **[N]** clean replays without a cloud model call.
- Built **FastAPI and Redis Streams** workers with PostgreSQL checkpoints and approval-bound submissions. Recorded **[X]** duplicate writes in **[Y]** crash and redelivery tests.
- Recovered **[R] of [D]** eligible UI changes with verified repairs and reduced p95 latency from **[A] to [B]** against a cloud agent on **[N]** matched successful runs.

Only use completed features, working links and measured values. If there is no cloud comparison, replace that latency claim with the observed number of rejected bad repairs. The [editable LaTeX fragment](docs/resume-entry.tex) keeps the future entry commented out.

### The 60-second demo

| Time | What the viewer sees |
|---|---|
| 0–10 s | Enter a room request. Show where the trace came from and the typed fields in version 1. |
| 10–22 s | Change the date and headcount. Replay and show the measured cloud call counter. |
| 22–38 s | Rename a control. Show the failed step, proposed change and verified preview. |
| 38–50 s | Make the Atlas button open Orion’s preview. Show the mismatch and empty receipt ledger. |
| 50–60 s | Approve a corrected mock request. Show one receipt and the benchmark summary. |

For a backend interview, lead with crash recovery. For an AI role, lead with the rejected suggestion and the controlled comparison. For a forward-deployed role, lead with a user's repeated task and what their feedback changed.
