#!/usr/bin/env bash
set -euo pipefail

# Keep the smoke test isolated even when run beside a developer's stack.
export COMPOSE_PROJECT_NAME="domproof_check_$$"
export DOMPROOF_PORT=58197 DOMPROOF_DB_PORT=58438 DOMPROOF_REDIS_PORT=58439
cleanup() {
  docker compose down -v
}
trap cleanup EXIT

docker compose up --build --wait --wait-timeout 120 -d
curl -fsS "http://127.0.0.1:$DOMPROOF_PORT/tour/" | grep -q 'Run it again'
curl -fsS "http://127.0.0.1:$DOMPROOF_PORT/tour/domproof-recorder.zip" -o /dev/null
# Use the API image's own httpx installation and the in-container loopback address.
docker compose exec -T api python - --url http://127.0.0.1:8000 --output /tmp/smoke.json < benchmarks/smoke.py
for service in api worker; do
  image=$(docker compose images -q "$service")
  docker image tag "$image" "domproof-tested-$service:local"
done
