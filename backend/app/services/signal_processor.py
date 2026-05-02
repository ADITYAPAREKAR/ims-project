"""
Signal Processor — Core Ingestion Logic
Debounce rule: 100 signals for same component_id within 10s
→ only 1 Work Item created, all signals linked via work_item_id.
"""

import asyncio
import logging
import uuid
from datetime import datetime

from sqlalchemy import select

from app.db.postgres import AsyncSessionLocal
from app.db.mongo import get_signals_collection
from app.db.redis_client import (
    get_debounce_work_item,
    set_debounce_work_item,
    invalidate_dashboard_cache,
    increment_signal_counter,
    get_redis,
)
from app.models.signal import SignalIngest, SignalDocument
from app.models.work_item import WorkItem, WorkItemStatus
from app.services.alert_strategy import AlertStrategySelector

logger = logging.getLogger(__name__)


async def process_signal(signal: SignalIngest) -> dict:
    await increment_signal_counter()

    work_item_id = await get_debounce_work_item(signal.component_id)
    is_new = False

    if not work_item_id:
        r = get_redis()
        lock_key = f"lock:{signal.component_id}"

        # Atomic SETNX — only the first worker wins and creates the Work Item
        locked = await r.set(lock_key, "1", nx=True, ex=30)

        if locked:
            alert = AlertStrategySelector.evaluate(
                component_id=signal.component_id,
                component_type=signal.component_type,
                error_type=signal.error_type,
                message=signal.message,
            )
            work_item_id = await _create_work_item(signal, alert)
            await set_debounce_work_item(signal.component_id, work_item_id)
            is_new = True
            logger.info(
                f"[NEW INCIDENT] WI {work_item_id} created for "
                f"{signal.component_id} [{alert.priority}]"
            )
        else:
            # Another worker already holds the lock — wait briefly and read the key
            await asyncio.sleep(0.15)
            work_item_id = await get_debounce_work_item(signal.component_id)

            if not work_item_id:
                # Fallback: lock holder hasn't written yet, wait a bit more
                await asyncio.sleep(0.2)
                work_item_id = await get_debounce_work_item(signal.component_id) or "unknown"

            is_new = False
            logger.debug(
                f"[DEBOUNCE] {signal.component_id} → waiting worker, "
                f"linked to WI {work_item_id}"
            )
    else:
        is_new = False
        logger.debug(f"[DEBOUNCE] {signal.component_id} → existing WI {work_item_id}")
        await _increment_signal_count(work_item_id)

    signal_id = await _store_signal(signal, work_item_id)
    await invalidate_dashboard_cache()

    return {"signal_id": signal_id, "work_item_id": work_item_id, "is_new": is_new}


async def _create_work_item(signal: SignalIngest, alert) -> str:
    async with AsyncSessionLocal() as session:
        async with session.begin():
            work_item = WorkItem(
                id=uuid.uuid4(),
                component_id=signal.component_id,
                title=alert.title,
                description=alert.description,
                priority=alert.priority,
                status=WorkItemStatus.OPEN,
                start_time=signal.timestamp or datetime.utcnow(),
                signal_count="1",
            )
            session.add(work_item)
            await session.flush()
            work_item_id = str(work_item.id)
    return work_item_id


async def _increment_signal_count(work_item_id: str):
    try:
        async with AsyncSessionLocal() as session:
            async with session.begin():
                result = await session.execute(
                    select(WorkItem).where(WorkItem.id == uuid.UUID(work_item_id))
                )
                work_item = result.scalar_one_or_none()
                if work_item:
                    current = int(work_item.signal_count or 0)
                    work_item.signal_count = str(current + 1)
    except Exception as e:
        logger.warning(f"[SIGNAL COUNT] Failed to increment for {work_item_id}: {e}")


async def _store_signal(signal: SignalIngest, work_item_id: str) -> str:
    collection = await get_signals_collection()
    signal_doc = SignalDocument(
        component_id=signal.component_id,
        component_type=signal.component_type,
        severity=signal.severity,
        error_type=signal.error_type,
        message=signal.message,
        payload=signal.payload,
        work_item_id=work_item_id,
        timestamp=signal.timestamp or datetime.utcnow(),
        host=signal.host,
        region=signal.region,
        environment=signal.environment,
    )
    doc = signal_doc.model_dump()
    doc["_id"] = doc.pop("id")
    await collection.insert_one(doc)
    return str(doc["_id"])