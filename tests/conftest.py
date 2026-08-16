import uuid

import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

from domproof.store import Registry


@pytest.fixture
async def registry():
    root = Registry()
    schema = "dp_test_" + uuid.uuid4().hex
    async with await root.connect() as db:
        await db.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    try:
        db = Registry(make_conninfo(root.dsn, options="-csearch_path=" + schema))
        await db.init()
        yield db
    finally:
        async with await root.connect() as db:
            await db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))
