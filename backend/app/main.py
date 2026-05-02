"""
IMS Backend — FastAPI Application Entry Point
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.db.postgres import create_tables, check_postgres
from app.db.mongo import create_mongo_indexes, close_mongo, check_mongodb
from app.db.redis_client import close_redis, check_redis, get_signal_throughput
from app.models.schemas import HealthResponse, ServiceHealth
from app.services.signal_queue import signal_queue
from app.services.signal_processor import process_signal
from app.routers import signals, work_items

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def throughput_reporter():
    while True:
        await asyncio.sleep(5)
        try:
            sps       = await get_signal_throughput()
            q_size    = signal_queue.size
            processed = signal_queue.processed
            logger.info(
                f"[THROUGHPUT] {sps:.2f} signals/sec | "
                f"Queue: {q_size} | Processed: {processed}"
            )
        except Exception as e:
            logger.warning(f"[THROUGHPUT] Error: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting IMS Backend...")
    await create_tables()
    await create_mongo_indexes()
    await signal_queue.start(process_signal)
    reporter_task = asyncio.create_task(throughput_reporter())
    logger.info("IMS Backend ready.")
    yield
    reporter_task.cancel()
    await signal_queue.stop()
    await close_mongo()
    await close_redis()
    logger.info("Shutdown complete.")


app = FastAPI(
    title="IMS — Incident Management System",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(signals.router)
app.include_router(work_items.router)


@app.get("/health", response_model=HealthResponse, tags=["System"])
async def health():
    pg    = await check_postgres()
    mongo = await check_mongodb()
    redis = await check_redis()
    overall = "ok" if all(s["status"] == "ok" for s in [pg, mongo, redis]) else "degraded"
    return HealthResponse(
        status=overall,
        service="IMS Backend",
        postgres=ServiceHealth(**pg),
        mongodb=ServiceHealth(**mongo),
        redis=ServiceHealth(**redis),
        timestamp=datetime.utcnow(),
    )


@app.get("/", tags=["System"])
async def root():
    return {"message": "IMS API is running", "docs": "/docs"}