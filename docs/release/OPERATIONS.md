# Operate and roll back Domproof

## Local launch

Run from the repository root. Use a dedicated checkout with Docker Compose and free ports 8097, 55438 and 55439. Initial installation downloads dependencies. The smoke checks use only intercepted pages once installed.

```bash
docker compose up -d --build --wait
docker compose ps
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python benchmarks/smoke.py --output smoke-report.json
```

Open [the dashboard](http://127.0.0.1:8097) and use **Workflows → Selector repair → Start run**. The default known alias should produce a verified change. Save v2 after checking its label. For Linux loopback Ollama access use the [Linux launch command](../development.md#docker-networking). Local repair and the release demo require the installed model. The offline smoke checks do not.

## Recover a workflow

In **Workflows → Version history**, inspect the older label and restore it as a new version. Existing runs keep the version they started with. Cancel queued work separately and check pending schedules before a rollback. The CLI registry has independent history. Use `domproof history --site lab` followed by `domproof rollback 1 --site lab` only when v1 is the intended plan.

## Recover a job

Check the trace ID in Runs and search `docker compose logs api worker` for that ID. A worker restart may leave a running lease until expiry. The dispatcher can redeliver that job. Reuse the original idempotency key for the same request. For an unknown submission, inspect the local receipt and payload before making any decision. Do not issue a second booking to resolve uncertainty.

## Back up before upgrading

Use the same Compose project name and environment throughout. Pause recurring work, let active jobs settle and arrange a maintenance window. Keep backups private and outside the repository. These commands assume the default database and user.

```bash
umask 077
docker compose stop api worker
docker compose exec -T db pg_dump -U domproof -Fc domproof > "$HOME/domproof-before-upgrade.dump"
docker compose exec -T db pg_restore --list < "$HOME/domproof-before-upgrade.dump" > /dev/null
```

Choose a new backup filename if this one already exists. Check each command before continuing. The database contains workspace records, queries and approval data. Preserve the existing browser session separately. A database backup alone cannot restore a lost browser cookie.

## Roll back the service

Keep the existing volume. To roll back the application, use a separate worktree at a known working tag such as v0.5. Stop the newer API and workers first. Restore a matching pre-upgrade backup into a fresh database under a separate project name and fresh Redis instance. Use alternate ports to prevent collisions. For example, in the older worktree with the original credentials configured, run the following with an unused project name.

```bash
export COMPOSE_PROJECT_NAME=domproof_restore
export DOMPROOF_DB_PORT=57438 DOMPROOF_REDIS_PORT=57439 DOMPROOF_PORT=8297
docker compose up -d --wait db queue
docker compose exec -T db pg_restore --exit-on-error -U domproof -d domproof < "$HOME/domproof-before-upgrade.dump"
docker compose up -d --build --wait api worker
python benchmarks/smoke.py --url http://127.0.0.1:8297 --output restore-smoke.json
```

Use an isolated browser profile for validation. Reconcile changes since the backup before switching. v0.5 lacks schedules, cancellation and MCP. A rollback drill against a real user database is outside this release. To stop a stack and retain data, use `docker compose down` without the volume-removal flag.
