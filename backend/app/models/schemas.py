"""
API Schemas — Pydantic v2
Request/Response models for all REST endpoints.
"""

from datetime import datetime
from typing import Optional, List, Any, Dict
from uuid import UUID
from pydantic import BaseModel, Field, field_validator

from app.models.work_item import WorkItemStatus, Priority, RootCauseCategory
from app.models.signal import SignalSeverity, ComponentType


class SignalIngestRequest(BaseModel):
    component_id:   str = Field(..., min_length=1, max_length=255)
    component_type: ComponentType
    severity:       SignalSeverity
    error_type:     str
    message:        str
    payload:        Dict[str, Any] = Field(default_factory=dict)
    host:           Optional[str] = None
    region:         Optional[str] = None
    environment:    Optional[str] = "production"
    timestamp:      Optional[datetime] = None


class SignalResponse(BaseModel):
    id:             str
    component_id:   str
    component_type: str
    severity:       str
    error_type:     str
    message:        str
    work_item_id:   Optional[str]
    timestamp:      datetime
    host:           Optional[str]
    region:         Optional[str]


class SignalIngestResponse(BaseModel):
    signal_id:    str
    work_item_id: str
    is_new:       bool
    message:      str


class RCACreateRequest(BaseModel):
    root_cause_category: RootCauseCategory
    timeline:            str = Field(..., min_length=10)
    fix_applied:         str = Field(..., min_length=10)
    prevention_steps:    str = Field(..., min_length=10)
    incident_start:      datetime
    incident_end:        datetime
    submitted_by:        Optional[str] = None

    @field_validator("incident_end")
    @classmethod
    def end_after_start(cls, v, info):
        if "incident_start" in info.data and v <= info.data["incident_start"]:
            raise ValueError("incident_end must be after incident_start")
        return v


class RCAResponse(BaseModel):
    id:                  UUID
    work_item_id:        UUID
    root_cause_category: str
    timeline:            str
    fix_applied:         str
    prevention_steps:    str
    incident_start:      datetime
    incident_end:        datetime
    mttr_minutes:        Optional[float]
    submitted_at:        datetime
    submitted_by:        Optional[str]

    class Config:
        from_attributes = True


class WorkItemResponse(BaseModel):
    id:           UUID
    component_id: str
    title:        str
    description:  Optional[str]
    priority:     str
    status:       str
    start_time:   datetime
    end_time:     Optional[datetime]
    created_at:   datetime
    updated_at:   datetime
    mttr_minutes: Optional[float]
    signal_count: str
    rca:          Optional[RCAResponse] = None

    class Config:
        from_attributes = True


class WorkItemStatusUpdate(BaseModel):
    status: WorkItemStatus


class WorkItemDetailResponse(WorkItemResponse):
    signals: List[SignalResponse] = []


class DashboardStats(BaseModel):
    total_open:          int = 0
    total_investigating: int = 0
    total_resolved:      int = 0
    total_closed:        int = 0
    p0_count:            int = 0
    p1_count:            int = 0
    p2_count:            int = 0
    avg_mttr_minutes:    Optional[float] = None
    signals_per_sec:     float = 0.0
    queue_size:          int = 0
    last_updated:        Optional[datetime] = None


class DashboardResponse(BaseModel):
    stats:     DashboardStats
    incidents: List[WorkItemResponse]


class ServiceHealth(BaseModel):
    status:  str
    latency: Optional[float] = None


class HealthResponse(BaseModel):
    status:    str
    service:   str
    postgres:  ServiceHealth
    mongodb:   ServiceHealth
    redis:     ServiceHealth
    timestamp: datetime = Field(default_factory=datetime.utcnow)