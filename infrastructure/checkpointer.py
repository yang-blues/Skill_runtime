"""Postgres Checkpointer生命周期管理"""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool


@asynccontextmanager
async def managed_postgres_checkpointer(
        db_uri:str,
        min_size: int = 1,
        max_size: int = 10,
) -> AsyncIterator[AsyncPostgresSaver]:
    """创建并管理Postgres 异步Checkpointer"""

    if not db_uri:
        raise ValueError("Postgres连接URI不能为空")

    async with AsyncConnectionPool(
        conninfo=db_uri,
        min_size=min_size,
        max_size=max_size,
        kwargs={
            "autocommit": True,
            "prepare_threshold":0,
            "row_factory":dict_row,
        }
    ) as pool:
        checkpointer = AsyncPostgresSaver(pool)

        #初始化Checkpoint 数据表及迁移

        await checkpointer.setup()
        yield checkpointer