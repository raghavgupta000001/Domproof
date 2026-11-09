"""Run via stdin in one worker pod on a disposable release."""

import asyncio
import uuid

from domproof.jobs import Jobs, Request


async def main():
    jobs = Jobs()
    owner = uuid.uuid4().hex
    await jobs.provision(owner)
    for i in range(18):
        await jobs.enqueue(owner, str(i), Request(site="lab", query=f"scale {i}", limit=1))
    rid = await jobs.enqueue(owner, "cancel", Request(site="lab", query="cancelled"))
    await jobs.cancel(owner, rid)
    print("Submitted 18 reads and cancelled one more")


asyncio.run(main())
