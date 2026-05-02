"""
Signals Router — POST /signals ingestion endpoint
"""

import logging
from fastapi import APIRouter, Depends, Request, HTTPException

from app.models.schemas import SignalIngestRequest, SignalIngestResponse
from app.services.rate_limiter import rate_limiter
from app.services.signal_queue import signal_queue
from app.models.signal import SignalIngest

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/signals", tags=["Signals"])


@router.post("", response_model=SignalIngestResponse, status_code=202)
async def ingest_signal(
    payload: SignalIngestRequest,
    request: Request,
    _: None = Depends(rate_limiter.check),
):
    signal   = SignalIngest(**payload.model_dump())
    enqueued = await signal_queue.enqueue(signal)

    if not enqueued:
        raise HTTPException(
            status_code=503,
            detail={
                "error": "queue_full",
                "message": "Signal queue is at capacity. Retry after 2 seconds.",
                "retry_after": 2,
            }
        )

    logger.debug(f"[INGESTION] Signal queued for {signal.component_id} (queue: {signal_queue.size})")

    return SignalIngestResponse(
        signal_id="queued",
        work_item_id="pending",
        is_new=False,
        message=f"Signal accepted and queued. Component: {signal.component_id}",
    )


@router.get("/stats", tags=["Signals"])
async def queue_stats():
    return {
        "queue_size": signal_queue.size,
        "processed":  signal_queue.processed,
    }