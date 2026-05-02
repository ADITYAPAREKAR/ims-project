"""
Work Items Router
GET    /work-items           → list incidents sorted by severity
GET    /work-items/:id       → incident detail + signals from MongoDB
PATCH  /work-items/:id/status → state transition
POST   /work-items/:id/rca   → submit RCA
GET    /dashboard            → Redis-cached dashboard
"""

import uuid
import logging
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.postgres import get_db
from app.db.mongo import get_signals_collection
from app.db.redis_client import get_dashboard_cache, set_dashboard_cache, get_signal_throughput
from app.services.signal_queue import signal_queue
from app.models.work_item import WorkItem, RCA, WorkItemStatus, Priority
from app.models.schemas import (
    WorkItemResponse, WorkItemDetailResponse, WorkItemStatusUpdate,
    RCACreateRequest, RCAResponse, DashboardResponse, DashboardStats,
)
from app.services.state_machine import validate_transition

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Work Items"])

PRIORITY_ORDER = {Priority.P0: 0, Priority.P1: 1, Priority.P2: 2, Priority.P3: 3}


@router.get("/dashboard", response_model=DashboardResponse)
async def get_dashboard(db: AsyncSession = Depends(get_db)):
    cached = await get_dashboard_cache()
    if cached:
        return cached
    result = await db.execute(
        select(WorkItem)
        .where(WorkItem.status != WorkItemStatus.CLOSED)
        .options(selectinload(WorkItem.rca))
    )
    items = result.scalars().all()
    items.sort(key=lambda x: PRIORITY_ORDER.get(x.priority, 99))
    stats = DashboardStats(
        total_open=sum(1 for i in items if i.status == WorkItemStatus.OPEN),
        total_investigating=sum(1 for i in items if i.status == WorkItemStatus.INVESTIGATING),
        total_resolved=sum(1 for i in items if i.status == WorkItemStatus.RESOLVED),
        p0_count=sum(1 for i in items if i.priority == Priority.P0),
        p1_count=sum(1 for i in items if i.priority == Priority.P1),
        p2_count=sum(1 for i in items if i.priority == Priority.P2),
        signals_per_sec=await get_signal_throughput(),
        queue_size=signal_queue.size,
        last_updated=datetime.utcnow(),
    )
    response = {
        "stats": stats.model_dump(),
        "incidents": [WorkItemResponse.model_validate(i).model_dump() for i in items],
    }
    await set_dashboard_cache(response)
    return response


@router.get("/work-items", response_model=List[WorkItemResponse])
async def list_work_items(
    status:   Optional[str] = Query(None),
    priority: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
):
    query = select(WorkItem).options(selectinload(WorkItem.rca))
    if status:
        query = query.where(WorkItem.status == status.upper())
    if priority:
        query = query.where(WorkItem.priority == priority.upper())
    result = await db.execute(query)
    items  = result.scalars().all()
    items.sort(key=lambda x: PRIORITY_ORDER.get(x.priority, 99))
    return items


@router.get("/work-items/{item_id}", response_model=WorkItemDetailResponse)
async def get_work_item(item_id: str, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(WorkItem)
        .where(WorkItem.id == uuid.UUID(item_id))
        .options(selectinload(WorkItem.rca))
    )
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Work Item not found")
    collection  = await get_signals_collection()
    cursor      = collection.find({"work_item_id": item_id}, sort=[("timestamp", -1)], limit=100)
    raw_signals = await cursor.to_list(length=100)
    signals = [
        {
            "id":             str(s.get("_id", "")),
            "component_id":   s.get("component_id", ""),
            "component_type": s.get("component_type", ""),
            "severity":       s.get("severity", ""),
            "error_type":     s.get("error_type", ""),
            "message":        s.get("message", ""),
            "work_item_id":   s.get("work_item_id"),
            "timestamp":      s.get("timestamp"),
            "host":           s.get("host"),
            "region":         s.get("region"),
        }
        for s in raw_signals
    ]
    response = WorkItemDetailResponse.model_validate(item)
    response.signals = signals
    return response


@router.patch("/work-items/{item_id}/status", response_model=WorkItemResponse)
async def update_status(
    item_id: str,
    payload: WorkItemStatusUpdate,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(WorkItem)
        .where(WorkItem.id == uuid.UUID(item_id))
        .options(selectinload(WorkItem.rca))
    )
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Work Item not found")
    has_complete_rca = item.rca is not None and item.rca.is_complete
    try:
        new_status = validate_transition(item.status, payload.status, has_complete_rca)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e))
    item.status     = new_status
    item.updated_at = datetime.utcnow()
    if new_status == WorkItemStatus.CLOSED:
        item.end_time = datetime.utcnow()
        if item.rca:
            item.mttr_minutes = item.rca.calculate_mttr()
    await db.commit()
    await db.refresh(item)
    return item


@router.post("/work-items/{item_id}/rca", response_model=RCAResponse)
async def submit_rca(
    item_id: str,
    payload: RCACreateRequest,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(WorkItem).where(WorkItem.id == uuid.UUID(item_id))
    )
    item = result.scalar_one_or_none()
    if not item:
        raise HTTPException(status_code=404, detail="Work Item not found")
    existing = await db.execute(
        select(RCA).where(RCA.work_item_id == uuid.UUID(item_id))
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="RCA already exists for this Work Item.")
    rca = RCA(
        work_item_id=uuid.UUID(item_id),
        root_cause_category=payload.root_cause_category,
        timeline=payload.timeline,
        fix_applied=payload.fix_applied,
        prevention_steps=payload.prevention_steps,
        incident_start=payload.incident_start,
        incident_end=payload.incident_end,
        submitted_by=payload.submitted_by,
    )
    if not rca.is_complete:
        raise HTTPException(
            status_code=422,
            detail="RCA is incomplete. All fields must be filled."
        )
    rca.mttr_minutes  = rca.calculate_mttr()
    db.add(rca)
    item.mttr_minutes = rca.mttr_minutes
    item.updated_at   = datetime.utcnow()
    await db.commit()
    await db.refresh(rca)
    logger.info(f"[RCA] Submitted for {item_id}. MTTR: {rca.mttr_minutes} min.")
    return rca