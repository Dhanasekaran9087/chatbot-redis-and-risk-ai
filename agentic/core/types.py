"""
Core type definitions for the agentic framework.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class AgentStatus(str, Enum):
    """Agent lifecycle status."""

    INITIALIZING = "initializing"
    READY = "ready"
    ACTIVE = "active"
    IDLE = "idle"
    BUSY = "busy"
    PAUSED = "paused"
    TERMINATING = "terminating"
    TERMINATED = "terminated"
    ERROR = "error"


class AgentCapability(str, Enum):
    """Standard agent capabilities."""

    REASONING = "reasoning"
    PLANNING = "planning"
    EXECUTION = "execution"
    LEARNING = "learning"
    COMMUNICATION = "communication"
    DELEGATION = "delegation"
    COORDINATION = "coordination"
    MONITORING = "monitoring"


class SecurityLevel(str, Enum):
    """Security classification levels."""

    PUBLIC = "public"
    INTERNAL = "internal"
    CONFIDENTIAL = "confidential"
    SECRET = "secret"


class AgentMetadata(BaseModel):
    """Agent metadata."""

    agent_id: UUID = Field(default_factory=uuid4)
    name: str
    description: str
    agent_type: str
    version: str = Field(default="1.0.0")
    capabilities: List[AgentCapability] = Field(default_factory=list)
    parent_id: Optional[UUID] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
    tags: Dict[str, str] = Field(default_factory=dict)


class SecurityContext(BaseModel):
    """Security context for agent operations."""

    user_id: Optional[str] = None
    roles: List[str] = Field(default_factory=list)
    permissions: List[str] = Field(default_factory=list)
    security_level: SecurityLevel = Field(default=SecurityLevel.INTERNAL)
    session_id: Optional[str] = None
    access_token: Optional[str] = None


class AgentState(BaseModel):
    """Agent state representation."""

    agent_id: UUID
    status: AgentStatus = Field(default=AgentStatus.INITIALIZING)
    current_task: Optional[str] = None
    context: Dict[str, Any] = Field(default_factory=dict)
    memory_snapshot: Dict[str, Any] = Field(default_factory=dict)
    checkpoint_id: Optional[str] = None
    error: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=datetime.utcnow)

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat(),
            UUID: lambda v: str(v),
        }


class TaskResult(BaseModel):
    """Result of a task execution."""

    task_id: str
    agent_id: UUID
    success: bool
    result: Any = None
    error: Optional[str] = None
    execution_time_ms: float
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class HealthStatus(BaseModel):
    """Agent health status."""

    agent_id: UUID
    is_healthy: bool
    status: AgentStatus
    last_heartbeat: datetime
    uptime_seconds: float
    active_tasks: int
    error_count: int
    metadata: Dict[str, Any] = Field(default_factory=dict)
