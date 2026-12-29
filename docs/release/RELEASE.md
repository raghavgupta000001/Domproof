# Domproof 1.0.0

This local release automates a small set of public lookups and simulates campus workflows. Start with the [dashboard](../../README.md#launch), [demo](demo.mp4) or [verification instructions](README.md#reproduce).

## Changes since v0.5

- One-time and recurring read schedules, cancellation, per-workspace throttling and MCP pairing. Approvals remain browser-only.
- A closed booking preview program, guarded action checks and a reproducible three-method fault benchmark.
- Synthetic Gemini and local vision experiments with masked, numbered targets and separate cloud configuration. They stay outside the dashboard.
- An optional worker Helm chart, queue-depth scaling and process recycling. The desktop stack uses a single worker by default.
- A Compose readiness check, release recording script, raw test evidence and a [rollback guide](OPERATIONS.md).

## Upgrade notes

Back up the database, then rebuild the API and worker together. Startup adds the client and schedule tables and due index. Old booking templates continue to work. The CLI registry remains separate. The MCP client and memory sampler are optional host dependencies. No Gemini key is required for the test suite, service or video.

## Verification scope

- The [benchmark report](README.md) distinguishes the failed initial gate from the post-fix regression run.
- The [clean Compose checks](clean-smoke.json) exercise nine outcomes, including intentional stops, a denial and an approved local receipt.
- The [demo evidence](demo.json) records package names, workflow versions and actual outcomes. The only public site required by that recording is PyPI.
- The [performance report](../performance/README.md) covers separate concurrency and single-node Kubernetes tests.

## Limits

This is a workstation release. Do not expose its API or development database to the public internet. There is no production user enrollment, general site login, unrestricted browsing, external booking submission or guarantee of exactly-once effects against external services. A model or site update can change results. The pilot was skipped, independent reproduction remains unverified and there is no live cloud-agent baseline.
