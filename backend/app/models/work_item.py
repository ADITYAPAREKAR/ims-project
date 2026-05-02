"""
Work Item & RCA Models — PostgreSQL (Source of Truth)
"""

import enum
import uuid
from typing import Optional

from sqlalchemy import (
    Column, String, DateTime, Float, ForeignKey,
    Enum as SAEnum, Text, func
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import relationship

from app.db.postgres import Base


class WorkItemStatus(str, enum.Enum):
    OPEN          = "OPEN"
    INVESTIGATING = "INVESTIGATING"
    RESOLVED      = "RESOLVED"
    CLOSED        = "CLOSED"


class Priority(str, enum.Enum):
    P0 = "P0"
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"


class RootCauseCategory(str, enum.Enum):
    INFRASTRUCTURE = "INFRASTRUCTURE"
    APPLICATION    = "APPLICATION"
    DATABASE       = "DATABASE"
    NETWORK        = "NETWORK"
    CONFIGURATION  = "CONFIGURATION"
    THIRD_PARTY    = "THIRD_PARTY"
    UNKNOWN        = "UNKNOWN"


class WorkItem(Base):
    __tablename__ = "work_items"

    id           = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    component_id = Column(String(255), nullable=False, index=True)
    title        = Column(String(500), nullable=False)
    description  = Column(Text, nullable=True)
    priority     = Column(SAEnum(Priority), nullable=False, default=Priority.P2)
    status       = Column(SAEnum(WorkItemStatus), nullable=False,
                          default=WorkItemStatus.OPEN, index=True)
    start_time   = Column(DateTime(timezone=True), nullable=False, default=func.now())
    end_time     = Column(DateTime(timezone=True), nullable=True)
    created_at   = Column(DateTime(timezone=True), nullable=False, default=func.now())
    updated_at   = Column(DateTime(timezone=True), nullable=False,
                          default=func.now(), onupdate=func.now())
    mttr_minutes = Column(Float, nullable=True)
    signal_count = Column(String(20), nullable=False, default="0")
    rca          = relationship("RCA", back_populates="work_item", uselist=False)


class RCA(Base):
    __tablename__ = "rca_records"

    id                  = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    work_item_id        = Column(UUID(as_uuid=True),
                                 ForeignKey("work_items.id", ondelete="CASCADE"),
                                 nullable=False, unique=True, index=True)
    root_cause_category = Column(SAEnum(RootCauseCategory), nullable=False)
    timeline            = Column(Text, nullable=False)
    fix_applied         = Column(Text, nullable=False)
    prevention_steps    = Column(Text, nullable=False)
    incident_start      = Column(DateTime(timezone=True), nullable=False)
    incident_end        = Column(DateTime(timezone=True), nullable=False)
    mttr_minutes        = Column(Float, nullable=True)
    submitted_at        = Column(DateTime(timezone=True), nullable=False, default=func.now())
    submitted_by        = Column(String(255), nullable=True)
    work_item           = relationship("WorkItem", back_populates="rca")

    @property
    def is_complete(self) -> bool:
        return all([
            self.root_cause_category is not None,
            self.timeline and self.timeline.strip(),
            self.fix_applied and self.fix_applied.strip(),
            self.prevention_steps and self.prevention_steps.strip(),
            self.incident_start is not None,
            self.incident_end is not None,
        ])

    def calculate_mttr(self) -> Optional[float]:
        if self.incident_start and self.incident_end:
            delta = self.incident_end - self.incident_start
            return round(delta.total_seconds() / 60, 2)
        return None