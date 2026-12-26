from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import settings

# Server-side prepared statements break behind transaction poolers, such as
# the pooled connection strings from Supabase and Neon.
CONNECT_ARGS = {"prepare_threshold": None, "connect_timeout": 10}


@lru_cache
def get_engine() -> AsyncEngine:
    return create_async_engine(settings.database_url, pool_pre_ping=True, connect_args=CONNECT_ARGS)


def db_session() -> AsyncSession:
    """Open a session. Use as: `async with db_session() as db, db.begin():`"""
    return async_sessionmaker(get_engine(), expire_on_commit=False)()


async def close_engine() -> None:
    if get_engine.cache_info().currsize:
        await get_engine().dispose()
        get_engine.cache_clear()
