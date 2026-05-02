"""
Signal Schema — MongoDB (Data Lake / Audit Log)
"""

from datetime import datetime
from typing import Optional, Any, Dict
from enum import Enum
from pydantic import BaseModel, Field
import uuid


class SignalSeverity(str, Enum):
    CRITICAL = "CRITICAL"
    HIGH     = "HIGH"
    MEDIUM   = "MEDIUM"
    LOW      = "LOW"


class ComponentType(str, Enum):
    RDBMS       = "RDBMS"
    API         = "API"
    MCP_HOST    = "MCP_HOST"
    ASYNC_QUEUE = "ASYNC_QUEUE"
    NOSQL       = "NOSQL"
    CACHE       = "CACHE"
    OTHER       = "OTHER"


class SignalDocument(BaseModel):
    id:             str = Field(default_factory=lambda: str(uuid.uuid4()))
    component_id:   str
    component_type: ComponentType
    severity:       SignalSeverity
    error_type:     str
    message:        str
    payload:        Dict[str, Any] = Field(default_factory=dict)
    work_item_id:   Optional[str] = None
    timestamp:      datetime = Field(default_factory=datetime.utcnow)
    received_at:    datetime = Field(default_factory=datetime.utcnow)
    host:           Optional[str] = None
    region:         Optional[str] = None
    environment:    Optional[str] = "production"

    class Config:
        collection_name = "signals"
        json_encoders = {datetime: lambda v: v.isoformat()}


class SignalIngest(BaseModel):
    component_id:   str
    component_type: ComponentType
    severity:       SignalSeverity
    error_type:     str
    message:        str
    payload:        Dict[str, Any] = Field(default_factory=dict)
    host:           Optional[str] = None
    region:         Optional[str] = None
    environment:    Optional[str] = "production"
    timestamp:      Optional[datetime] = None


COMPONENT_PRIORITY_MAP: Dict[ComponentType, str] = {
    ComponentType.RDBMS:       "P0",
    ComponentType.API:         "P1",
    ComponentType.MCP_HOST:    "P1",
    ComponentType.ASYNC_QUEUE: "P1",
    ComponentType.NOSQL:       "P1",
    ComponentType.CACHE:       "P2",
    ComponentType.OTHER:       "P3",
}