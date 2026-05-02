"""
MongoDB Connection — Motor (async)
Data Lake: stores all raw signal payloads as audit log.
"""

import os
import time
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

MONGO_URL = os.getenv("MONGO_URL", "mongodb://mongodb:27017")
MONGO_DB  = os.getenv("MONGO_DB", "ims_signals")

_client: AsyncIOMotorClient = None
_db: AsyncIOMotorDatabase = None


def get_mongo_client() -> AsyncIOMotorClient:
    global _client
    if _client is None:
        _client = AsyncIOMotorClient(
            MONGO_URL,
            maxPoolSize=50,
            minPoolSize=5,
            serverSelectionTimeoutMS=5000,
        )
    return _client


def get_mongo_db() -> AsyncIOMotorDatabase:
    global _db
    if _db is None:
        _db = get_mongo_client()[MONGO_DB]
    return _db


async def get_signals_collection():
    db = get_mongo_db()
    return db["signals"]


async def create_mongo_indexes():
    collection = await get_signals_collection()
    await collection.create_index("work_item_id")
    await collection.create_index([("component_id", 1), ("timestamp", -1)])
    await collection.create_index("timestamp")
    await collection.create_index("severity")


async def check_mongodb() -> dict:
    try:
        start = time.monotonic()
        client = get_mongo_client()
        await client.admin.command("ping")
        latency = round((time.monotonic() - start) * 1000, 2)
        return {"status": "ok", "latency": latency}
    except Exception:
        return {"status": "error", "latency": None}


async def close_mongo():
    global _client
    if _client:
        _client.close()
        _client = None