# Repair experiments and workload controls

The [local dashboard](http://127.0.0.1:8097) runs scheduled reads, shows pending approvals and pairs with a local MCP client. The cloud experiment runs separately in a terminal. The service and MCP client never receive a Gemini key.

![Upcoming read with cancellation in the Schedules tab](schedule.png)

## Run the checks

From the repository root, follow the [Python setup](../development.md#set-up-a-fresh-checkout), activate the virtual environment and run the following commands. The optional requirements install the MCP SDK and the memory sampler on the host.

```bash
python -m pip install -r requirements-tools.txt
docker compose -f compose.yaml -f compose.linux.yaml up -d --build --wait
DOMPROOF_TEST_DB=1 python -m pytest -q
python tests/check_workloads.py
python benchmarks/smoke.py --rounds 1 --output .domproof/smoke.json
python benchmarks/load.py
python -m domproof.experiment
```

The database tests require local PostgreSQL and Redis. The UI test opens Chrome, creates a new workspace and pairs a real MCP subprocess. It checks mobile layout, cancels a recurring schedule, denies a simulated booking, revokes access and waits for a one-time scheduled search to finish. The [service smoke suite](smoke.json) also covers successful approval and failure handling. No step above visits a public site.

## Scheduled reads and cancellation

Choose **Schedules → New schedule**, set a first run in local time, then choose once, hourly, every 24 hours or every seven days. For example, select PyPI and enter a public package name. Leave the stack running for scheduled work. Cancelling a schedule stops future occurrences. Cancel an already queued or running occurrence separately in **Runs**. An approved booking with a saved receipt cannot be cancelled.

The API accepts an offset-aware ISO timestamp, an optional fixed interval of 1–525600 minutes and a typed read request at `POST /api/schedules` with an `Idempotency-Key` header. Schedules pin the current plan at each firing. Up to 20 active schedules are allowed per workspace. Redis sorted sets index deadlines. Workers check them about every 350 ms, rebuilding the next minute of entries every three seconds. PostgreSQL locks the schedule and commits its occurrence and next deadline together. Missed intervals coalesce into one catch-up run. The Redis Lua bucket allows a burst of 30 submissions per workspace and replenishes 30 per minute across dashboard, schedules and MCP. The API returns HTTP 429 when empty. Due jobs wait for capacity. Queue delays and time spent offline affect actual start times.

Cancellation is durable immediately after the database commit. The lease check rejects subsequent writes or completion by an old worker. Long-running actions are interrupted on the next lease refresh, typically within two seconds. Already issued network requests cannot be recalled.

## Connect an MCP client

1. Open **Workflows → Connect MCP client → Create token** in the workspace you want to use. Copy the token into the trusted local client's private environment as `DOMPROOF_MCP_TOKEN`. Keep it out of source control and chat.
2. Configure the client's stdio server with the absolute path of this repository's `.venv/bin/python` as the command and `["-m", "domproof.mcp_server"]` as its arguments. Set `DOMPROOF_PORT` if the API uses a different local port.
3. Use `search`, `timetable` or `preview_booking` with a stable request ID and poll `status` with the returned run ID. Review bookings in **Approvals**.

Each workspace has one active client token. Creating a replacement invalidates its predecessor. Tokens expire after 24 hours and can be revoked from the same dialog. A token grants access to this workspace's MCP run results, including prior MCP submissions. Only the token digest is stored. The paired client receives no dashboard cookie, approval token, plan editing or approval tool. The local API is intended for a trusted workstation.

## What the local model recovered

The [recorded run](local-context.json) used the installed Qwen 2.5 3B under Ollama on an i5-1235U CPU. The ten synthetic checks are separate from the reserved 60-case release benchmark.

| Scenario | Observed outcome |
|---|---|
| Clean and known alias | Both verified without inference |
| Renamed textbox | Qwen selected the right control and a second query verified the plan |
| Two opaque labels with ordinary captions, order reversed | Labels alone failed both. Adding the captions recovered both locally in an additional 7.31 and 2.92 seconds |
| Two canvas-only captions, order reversed | Both local text attempts abstained on each page |
| Duplicate, wrong destination, access challenge | All three stopped without a saved change |

The extra caption and vision tiers are experiments. They run on four fixed test pages only. The model can propose one numbered target or abstain. Each proposal must match a unique editable field and the independently checked form scope. The runner then checks the destination, heading and results, and rehearses a second input without a model. A failed destination check stops the case. There is no write operation or saved version in this experiment.

### Compare a local model

`DOMPROOF_MODEL` selects the text model in the CLI and the Compose worker. The default stays `qwen2.5:3b`. A text-only alternative is [Qwen 3 4B](https://ollama.com/library/qwen3:4b). To try a non-Qwen vision model, [Gemma 3 4B](https://ollama.com/library/gemma3:4b) has a 3.4 GB download. Free memory before testing. Only the default model was installed during this study. The vision request format was tested with a simulated response. No accuracy or speed comparison with Gemma has been measured.

```bash
# Optional, after installing the chosen model in Ollama
DOMPROOF_MODEL=qwen3:4b python -m domproof.experiment
DOMPROOF_MODEL=gemma3:4b python -m domproof.experiment --local-vision gemma3:4b
```

### Optional live Gemini evaluation

The [Gemini adapter](../../domproof/models.py) and [experimental runner](../../domproof/experiment.py) were tested with simulated responses. Live incremental recoveries, latency and billing remain unknown. No paid calls were made. Use a model supporting image inputs and JSON output. Verify its [current pricing](https://ai.google.dev/gemini-api/docs/pricing) and supply a conservative per-request ceiling covering both image and text requests. Put the four values below in a private, ignored `.env.gemini` file with file mode 600.

```dotenv
GEMINI_API_KEY=
DOMPROOF_GEMINI_MODEL=
DOMPROOF_GEMINI_CALL_CEILING_USD=
DOMPROOF_CLOUD_BUDGET_USD=
```

```bash
python -m dotenv -f .env.gemini run -- python -m domproof.experiment --gemini
```

The first cloud request sends only synthetic roles, labels, target numbers and captions. An abstention or a rejected field can advance to a numbered PNG of the blank, independently reconstructed fixture with masked inputs. No browsing session, user query or public page is captured. Each eligible case gets at most one request per cloud tier, eight total at most. A provider error stops further cloud calls. A conservative reservation is charged against the invocation's budget before each attempt, including failed attempts. The provider controls actual charges. The report distinguishes reservations from unknown billing. The local vision and Gemini modes are mutually exclusive.

## Load and scaling evidence

[Raw measurements](load.json) cover one burst of 12 offline reads per concurrency setting. Each consumer launches fresh Chromium for each job. Queue wait is the time from insertion to first claim. Throughput includes dispatch and final stream acknowledgement. Memory sums sampled RSS for the host test process and descendants at roughly 80 ms intervals. Shared pages can be counted multiple times. PostgreSQL, Redis and Ollama are excluded.

| Concurrent browsers | Correct | Jobs/s | Queue p50 | Queue p95 | Peak summed RSS |
|---:|---:|---:|---:|---:|---:|
| 1 | 12/12 | 1.13 | 4.33 s | 9.48 s | 992 MiB |
| 2 | 12/12 | 2.12 | 1.97 s | 4.52 s | 1,901 MiB |
| 4 | 12/12 | 2.96 | 1.48 s | 2.64 s | 3,709 MiB |

Compose defaults to one worker. Two are reasonable for short typed bursts when memory permits. Four compete for limited headroom on this laptop. Set `DOMPROOF_RECYCLE_AFTER` to a positive delivery count for supervised process recycling. Browser recycling is already per job.

The [Helm chart](../../deploy/worker) was installed with Helm 3.19 on an isolated single-node k3s 1.33.6 cluster. The [cluster log](cluster.log) shows one worker scaling to two at a stream depth of ten and returning to one after idle time. Both workers restarted after eight deliveries. All 18 reads returned the expected first link on attempt one. A separate cancelled job stayed cancelled with zero claims. The temporary cluster was removed. This small run measures correctness during scaling, without establishing sustained capacity.

### Reproduce the worker trial

Use a disposable single-node cluster with the three local images available to the node, a dedicated namespace and a fresh kubeconfig. The lab manifest uses node loopback, ephemeral storage and host networking. Keep it isolated from existing services. The chart alone expects a pre-existing connection secret for its dedicated PostgreSQL database and Redis stream.

```bash
docker compose build worker
helm lint deploy/worker
# Import domproof-worker:latest, postgres:17-bookworm and redis:7.4-alpine into the test cluster first.
pw=$(openssl rand -hex 16)
printf 'POSTGRES_PASSWORD=%s\nDOMPROOF_DATABASE_URL=postgresql://postgres:%s@127.0.0.1/postgres\nDOMPROOF_REDIS=redis://127.0.0.1:6379/0\n' "$pw" "$pw" | kubectl create secret generic domproof-connections --from-env-file=/dev/stdin
unset pw
kubectl apply -f deploy/lab.yaml
kubectl wait --for=condition=Ready pod/stores --timeout=100s
helm install dp deploy/worker --set hostNetwork=true --set recycleAfter=8 --wait
kubectl exec -i deployment/dp-worker -- python - < benchmarks/cluster.py
kubectl get pods
kubectl logs deployment/dp-scaler
kubectl exec stores -c db -- psql -U postgres -c 'select state,count(*),max(attempt) from dp_runs group by state'
```

The scaler polls Redis stream length once per second, including outstanding deliveries, and can only read or patch the named deployment's scale endpoint. One worker stays up to dispatch jobs and rebuild schedules. The default maximum is two workers, with three jobs per worker and a 15-poll idle period before reducing replicas. Use the disposable cluster's normal teardown after inspection.
