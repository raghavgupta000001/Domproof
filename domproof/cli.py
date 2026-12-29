"""Local single-user CLI. Only explicitly requested output contains public search data."""

import argparse
import asyncio
import json
import sys
import time
import uuid
from pathlib import Path

import psycopg
from playwright.async_api import Error
from pydantic import ValidationError

from .browser import browser, run
from .lab import SCENARIOS
from .models import route_request
from .store import Registry
from .workflow import Inputs, Stop


def parser():
    cli = argparse.ArgumentParser(
        prog="domproof", description="Teach and replay public repository searches"
    )
    subs = cli.add_subparsers(dest="command", required=True)
    subs.add_parser("init", help="Initialize the local PostgreSQL registry")
    for command in [
        "baseline",
        "teach",
        "replay",
        "ask",
        "discover",
        "history",
        "show",
        "rollback",
    ]:
        sub = subs.add_parser(command)
        if command != "discover":
            sub.add_argument(
                "--site",
                choices=["github", "lab", "wikipedia", "rail", "pypi", "jobs"],
                default="github",
            )
        if command in {"show", "replay"}:
            sub.add_argument("--version", type=int)
        if command == "rollback":
            sub.add_argument("version", type=int)
        if command in {"history", "show", "rollback"}:
            continue
        if command == "discover":
            sub.set_defaults(site="lab", case="rename", query="demo", limit=2)
            sub.add_argument("--provider", choices=["local", "gemini"], default="local")
        else:
            sub.add_argument(
                "query", help="Public search text or, for ask, a plain English request"
            )
            if command != "ask":
                sub.add_argument("--limit", type=int, choices=range(1, 6), default=5)
            sub.add_argument("--case", choices=list(SCENARIOS), default="clean")
        if command in {"replay", "ask"}:
            sub.add_argument("--repair", choices=["off", "local"], default="off")
            sub.add_argument(
                "--accept-label", help="Publish only this exact verified selector change"
            )
        sub.add_argument("--record", type=Path, metavar="VIDEO.webm")
        sub.add_argument("--headed", action="store_true")
    return cli


async def execute(args, db):
    command = args.command
    if command == "init":
        await db.init()
        return {"initialized": True}
    site = args.site
    if command == "history":
        return {"versions": await db.history(site)}
    if command == "show":
        revision = await db.load(site, args.version)
        return {"version": revision.version, "workflow": revision.workflow.model_dump()}
    if command == "rollback":
        return {"version": await db.rollback(site, args.version)}
    if args.record and (args.record.suffix != ".webm" or args.record.exists()):
        raise Stop("USE_NEW_WEBM_PATH")
    if command == "ask":
        site, inputs = await route_request(args.query, site)
    else:
        inputs = Inputs(query=args.query, limit=args.limit)
    plan = None
    version = None
    if command in {"replay", "ask"}:
        rev = await db.load(site, getattr(args, "version", None))
        plan = rev.workflow
        version = rev.version
    elif command in {"teach", "discover"}:
        versions = await db.history(site)
        version = versions[-1]["version"] if versions else 0
    mode = getattr(args, "repair", "off")
    async with browser(args.headed) as instance:
        result = await run(
            instance,
            site,
            inputs,
            plan,
            case=args.case,
            mode=mode,
            record=args.record,
            discovery=getattr(args, "provider", None),
        )
        diff = None
        if plan and result.plan != plan:
            diff = {"from": plan.label, "to": result.plan.label, "parent": version}
        approved = getattr(args, "accept_label", None)
        if approved is not None and (not diff or approved != diff["to"]):
            raise Stop("LABEL_APPROVAL_MISMATCH")
        if command in {"teach", "discover"} or approved is not None:
            if not result.results:
                raise Stop("EMPTY_TEACHING_RESULT")
            # Require an independent, inference-free rehearsal using changed inputs.
            other = Inputs(
                query="latest"
                if site == "jobs"
                else ("requests" if inputs.query != "requests" else "fastapi")
                if site == "pypi"
                else ("12002" if inputs.query != "12002" else "12951")
                if site == "rail"
                else "Solar system"
                if site == "wikipedia" and inputs.query != "Solar system"
                else "Physics"
                if site == "wikipedia"
                else "web frameworks language:Python"
                if inputs.query != "web frameworks language:Python"
                else "task queues language:Python",
                limit=1 if inputs.limit != 1 else 2,
            )
            repeat = await run(instance, site, other, result.plan, case=args.case)
            if repeat.plan != result.plan or not repeat.results:
                raise Stop("REHEARSAL_FAILED")
            version = await db.publish(
                result.plan, version, "verified selector repair" if diff else command
            )
    return {
        "site": site,
        "version": version,
        "inputs": inputs.model_dump(),
        "selector": result.method,
        "diff": diff,
        "patch_saved": approved is not None,
        "cloud_calls": int(result.method == "gemini"),
        "local_calls": int(command == "ask" and site in {"lab", "github"})
        + int(result.method == "local"),
        "steps": [{"op": e.op, "ms": e.elapsed_ms} for e in result.trace],
        "results": result.results,
    }


def main():
    args = parser().parse_args()
    start = time.monotonic()
    run_id = uuid.uuid4().hex
    try:
        output = asyncio.run(execute(args, Registry()))
    except Stop as exc:
        output = {"error": str(exc)}
    except ValidationError:
        output = {"error": "INVALID_INPUT_OR_PLAN"}
    except psycopg.Error:
        output = {
            "error": "DATABASE_ERROR",
            "next": "Check docker compose up -d --wait db and domproof init",
        }
    except Error:
        output = {
            "error": "BROWSER_ERROR",
            "next": "Check Chrome and Playwright FFmpeg installations",
        }
    if output.get("error") in {"CLARIFY_REQUEST", "NEED_TOPIC", "NEED_PUBLIC_TOPIC"}:
        output["next"] = "Which public repository topic should I search for?"
    if output.get("error") == "UNSUPPORTED_REQUEST":
        output["next"] = (
            "Try a GitHub repository search, a Wikipedia topic or a PyPI package lookup."
        )
    if output.get("error") == "VERSION_NOT_FOUND":
        output["next"] = "Run domproof teach for the same site first."
    entry = {
        "run_id": run_id,
        "command": args.command,
        "site": getattr(args, "site", None),
        "elapsed_ms": round((time.monotonic() - start) * 1000),
        **{
            k: output[k]
            for k in ["version", "steps", "error", "selector", "cloud_calls", "local_calls"]
            if k in output
        },
    }
    folder = Path(".domproof")
    folder.mkdir(exist_ok=True, mode=0o700)
    with (folder / "runs.jsonl").open("a") as log:
        log.write(json.dumps(entry) + "\n")
    print(json.dumps({"run_id": run_id, **output}, indent=2))
    if "error" in output:
        sys.exit(1)
