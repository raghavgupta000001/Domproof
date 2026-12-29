"""Rolling, workspace scoped evidence from public workflows only."""

from .jobs import READS

PUBLIC = [s for s in READS if s != "lab"]
STATS = """
SELECT site, count(*) AS runs,
 count(*) FILTER (WHERE state='completed') AS completed,
 count(*) FILTER (WHERE state='failed') AS failed,
 count(*) FILTER (WHERE state IN ('queued','running')) AS active,
 count(*) FILTER (WHERE state='completed' AND calls=0 AND cloud_calls=0) AS without_ai,
 count(*) FILTER (WHERE patch IS NOT NULL AND patch <> 'null'::jsonb AND NOT (patch ? 'plan')) AS repairs,
 sum(calls) AS local_calls, sum(cloud_calls) AS cloud_calls,
 count(*) FILTER (WHERE state='completed' AND calls=0 AND cloud_calls=0
 AND NOT coalesce((request->>'teach')::boolean,false) AND NOT (request->>'natural')::boolean) AS replays,
 count(*) FILTER (WHERE patch ? 'plan') AS taught,
 avg(extract(epoch from finished-created)) FILTER (WHERE state='completed')::float AS average_seconds,
 sum((cloud_usage->>'totalTokenCount')::bigint) AS cloud_tokens,
 count(*) FILTER (WHERE cloud_calls>0 AND cloud_usage->>'totalTokenCount' IS NULL) AS unmetered,
 sum(tokens) AS local_tokens, sum(cloud_reserved)::float AS reserved_usd,
 percentile_disc(0.95) WITHIN GROUP (ORDER BY extract(epoch from started-created)::float)
   FILTER (WHERE started IS NOT NULL) AS queue_p95_seconds,
 percentile_disc(0.95) WITHIN GROUP (ORDER BY extract(epoch from finished-created)::float)
   FILTER (WHERE state='completed') AS p95_seconds
FROM dp_runs WHERE created >= now()-interval '14 days' AND site=ANY(%s)
 AND (%s::text IS NULL OR owner=%s) GROUP BY site ORDER BY site
"""
# Compare successful, typed reads with the same limit. Never treat a failed
# request or a ranking change as an added or removed result.
CHANGES = """
WITH samples AS (
 SELECT id,site,request->>'query' AS query,finished,result,
 lag(result) OVER w AS previous, lag(id) OVER w AS prior_id
 FROM dp_runs WHERE owner=%s AND site=ANY(%s) AND state='completed'
 AND NOT (request->>'natural')::boolean AND jsonb_typeof(result)='array'
 AND finished >= now()-interval '14 days'
 WINDOW w AS (PARTITION BY site,request->>'query',request->>'limit' ORDER BY finished,id)
)
SELECT * FROM samples WHERE previous IS NOT NULL
AND NOT (previous @> result AND result @> previous)
ORDER BY finished DESC LIMIT 30
"""


async def stats(jobs, owner):
    async with jobs.db() as db:
        return await (await db.execute(STATS, (PUBLIC, owner, owner))).fetchall()


async def report(jobs, owner):
    async with jobs.db() as db:
        changes = await (await db.execute(CHANGES, (owner, PUBLIC))).fetchall()
    for entry in changes:
        before, after = entry.pop("previous"), entry.pop("result")
        entry["added"] = [row for row in after if row not in before]
        entry["removed"] = [row for row in before if row not in after]
    return {"days": 14, "sites": await stats(jobs, owner), "changes": changes}


def prometheus(rows):
    # DB snapshots can decrease as runs age out of the window. All metrics are gauges.
    lines = []
    for key in sorted({k for row in rows for k in row} - {"site"}):
        metric = f"domproof_{key}"
        lines.append(
            f"# HELP {metric} {key.replace('_', ' ')} for public reads created in the last 14 days."
        )
        lines.append(f"# TYPE {metric} gauge")
        for row in rows:
            if row[key] is not None and row["site"] in PUBLIC:
                lines.append(f'{metric}{{site="{row["site"]}"}} {row[key]}')
    return "\n".join(lines) + "\n"
