"""Local Kubernetes trial. One scaler per stream, always keep a dispatcher alive."""

import asyncio
import math
import os
import ssl
from pathlib import Path

import httpx
from redis.exceptions import RedisError

from .worker import STREAM, redis_client


def desired(depth, current, idle, maximum, per_worker):
    if depth:
        return max(current, min(maximum, math.ceil(depth / per_worker)))
    return 1 if idle >= 15 else current


async def scale():
    account = Path("/var/run/secrets/kubernetes.io/serviceaccount")
    deployment = os.environ["DEPLOYMENT"]
    maximum = int(os.environ["MAX_WORKERS"])
    batch = int(os.environ["PER_WORKER"])
    namespace = (account / "namespace").read_text().strip()
    host = os.environ["KUBERNETES_SERVICE_HOST"]
    url = f"https://{host}/apis/apps/v1/namespaces/{namespace}/deployments/{deployment}/scale"
    tls = ssl.create_default_context(cafile=str(account / "ca.crt"))
    idle = 0
    async with redis_client() as redis, httpx.AsyncClient(verify=tls, trust_env=False) as api:
        while True:
            try:
                headers = {"Authorization": "Bearer " + (account / "token").read_text().strip()}
                depth = await redis.xlen(STREAM)
                current = (
                    (await api.get(url, headers=headers))
                    .raise_for_status()
                    .json()["spec"]["replicas"]
                )
                idle = 0 if depth else idle + 1
                count = desired(depth, current, idle, maximum, batch)
                if current != count:
                    headers["Content-Type"] = "application/merge-patch+json"
                    (
                        await api.patch(url, headers=headers, json={"spec": {"replicas": count}})
                    ).raise_for_status()
                    print(f"depth={depth} workers={current}->{count}", flush=True)
            except (RedisError, httpx.HTTPError) as exc:
                idle = 0
                print(type(exc).__name__, flush=True)
            await asyncio.sleep(1)


if __name__ == "__main__":
    asyncio.run(scale())
