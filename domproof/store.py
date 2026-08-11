"""Version history is append-only. Rollback publishes a new version."""

import os
from dataclasses import dataclass
from urllib.parse import quote

import psycopg
from psycopg.types.json import Jsonb

from .workflow import Site, Stop, Workflow


@dataclass(frozen=True)
class Revision:
    version: int
    workflow: Workflow


class Registry:
    def __init__(self, dsn=None):
        password = quote(os.getenv("DOMPROOF_DB_PASSWORD", "local-domproof"), safe="")
        self.dsn = dsn or os.getenv(
            "DOMPROOF_DATABASE_URL", f"postgresql://domproof:{password}@127.0.0.1:55438/domproof"
        )

    async def connect(self):
        return await psycopg.AsyncConnection.connect(self.dsn, connect_timeout=5)

    async def init(self):
        async with await self.connect() as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS domproof_versions (
                    site text NOT NULL, version integer NOT NULL CHECK (version>0),
                    plan jsonb NOT NULL, reason text NOT NULL,
                    created_at timestamptz NOT NULL DEFAULT now(),
                    PRIMARY KEY(site,version),
                    CHECK(plan->>'site'=site))
            """)
            await db.execute("""
                CREATE OR REPLACE FUNCTION domproof_immutable() RETURNS trigger LANGUAGE plpgsql
                AS $$ BEGIN RAISE EXCEPTION 'version history is immutable'; END $$
            """)
            await db.execute("""
                CREATE OR REPLACE TRIGGER domproof_no_edits
                BEFORE UPDATE OR DELETE ON domproof_versions
                FOR EACH ROW EXECUTE FUNCTION domproof_immutable()
            """)

    async def load(self, site: Site, version: int | None = None) -> Revision:
        async with await self.connect() as db:
            row = await (
                await db.execute(
                    """
                SELECT version,plan::text FROM domproof_versions
                WHERE site=%s AND version=coalesce(%s::integer,version)
                ORDER BY version DESC LIMIT 1
            """,
                    (site, version),
                )
            ).fetchone()
        if row is None:
            raise Stop("VERSION_NOT_FOUND")
        plan = Workflow.model_validate_json(row[1])
        if plan.site != site:
            raise Stop("SITE_MISMATCH")
        return Revision(row[0], plan)

    async def history(self, site: Site):
        async with await self.connect() as db:
            rows = await (
                await db.execute(
                    """
                SELECT version,plan->>'label',reason,created_at FROM domproof_versions
                WHERE site=%s ORDER BY version
            """,
                    (site,),
                )
            ).fetchall()
        return [
            {"version": v, "label": label, "reason": r, "created_at": t.isoformat()}
            for v, label, r, t in rows
        ]

    async def publish(self, plan: Workflow, parent: int, reason: str) -> int:
        async with await self.connect() as db:
            await db.execute(
                "SELECT pg_advisory_xact_lock(hashtext(%s))", ("domproof:" + plan.site,)
            )
            head = await (
                await db.execute(
                    "SELECT coalesce(max(version),0) FROM domproof_versions WHERE site=%s",
                    (plan.site,),
                )
            ).fetchone()
            if head[0] != parent:
                raise Stop("STALE_VERSION")
            await db.execute(
                """
                INSERT INTO domproof_versions(site,version,plan,reason) VALUES (%s,%s,%s,%s)
            """,
                (plan.site, parent + 1, Jsonb(plan.model_dump(mode="json")), reason),
            )
        return parent + 1

    async def rollback(self, site: Site, version: int):
        current = await self.load(site)
        old = await self.load(site, version)
        if version >= current.version:
            raise Stop("NOT_AN_OLDER_VERSION")
        return await self.publish(old.workflow, current.version, f"rollback to v{version}")
