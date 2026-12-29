# ADR 001 · Keep effects under runner control

**Status** Accepted for the local release.

## Problem

A model can suggest the wrong field or follow text embedded in a page. A worker can crash after a write succeeds. Neither problem can be solved by trusting a generated script or a queue acknowledgement.

## Decision

1. A demonstration produces a versioned, typed plan. Public lookups have fixed origins, fixed actions and destination checks. The simulator has a separate, closed sequence of room, date, time, seat count, preview and verification. Existing v0.5 booking rows without steps resolve to the original built-in sequence.
2. Match stable controls first. Optional model proposals are limited to the offered labels. In the release benchmark, a model abstention can fall back to one explicit preview action on the controlled portal. Ambiguous controls and changed effects stop. Reopen the form after approval and compare every field again.
3. Keep authority in PostgreSQL. The browser session owns a workflow history. A request key identifies a submission, a lease fences stale workers and a unique receipt binds the exact booking. The preview, token, owner, version and expiry must agree. A paired MCP client cannot decide.
4. Redis Streams deliver run IDs. A transactional outbox recreates missed deliveries. A sorted set indexes upcoming jobs and an atomic token bucket bounds bursts. A fresh browser context isolates cookies. Model failure leaves typed replay available.
5. Cloud experiments run in a separate command with fixed synthetic inputs, guarded attempts and explicit cost estimates. No dashboard model can approve a booking. Logs omit prompts and credentials.

## Consequences

A real site integration needs independent validation of its read boundaries. A third-party write would require a reliable receipt lookup or an explicit manual reconciliation path before any retry. The local receipt guarantee stops at the simulator. This release trades general web navigation for a small, testable set of workflows.

## Alternatives considered

Generating arbitrary browser commands would make authorization, retries and reproducible comparisons harder. Storing authority in Redis alone would couple write correctness to queue retention. Running every lookup through a cloud model would add cost and require sending inputs to another service. The current design keeps those dependencies outside typed replay.
