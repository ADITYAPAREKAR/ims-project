"""
PostgreSQL Connection — AsyncPG + SQLAlchemy async
Source of Truth for Work Items and RCA records.
"""

import os
import time
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+asyncpg://ims_user:ims_pass@postgres:5432/ims_db"
)

# Strip ssl=disable from URL and pass via connect_args instead
# asyncpg does not support ssl=disable in the URL string
if "ssl=disable" in DATABASE_URL:
    DATABASE_URL = DATABASE_URL.replace("?ssl=disable", "").replace("&ssl=disable", "")

engine = create_async_engine(
    DATABASE_URL,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,
    echo=False,
    connect_args={"ssl": False},  # disable SSL for local Docker
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def create_tables():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


async def check_postgres() -> dict:
    try:
        start = time.monotonic()
        async with AsyncSessionLocal() as session:
            await session.execute(__import__('sqlalchemy').text("SELECT 1"))
        latency = round((time.monotonic() - start) * 1000, 2)
        return {"status": "ok", "latency": latency}
    except Exception as e:
        return {"status": "error", "latency": None}