"""
Base memory interface and models.

Provides:
- Memory entry models
- Base memory interface
- Memory types and metadata
"""

from abc import ABC, abstractmethod
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class MemoryType(str, Enum):
    """Types of memory."""

    EPISODIC = "episodic"
    SEMANTIC = "semantic"
    WORKING = "working"
    SHARED = "shared"
    PROCEDURAL = "procedural"


class MemoryImportance(str, Enum):
    """Memory importance levels."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class MemoryEntry(BaseModel):
    """A single memory entry."""

    memory_id: UUID = Field(default_factory=uuid4)
    agent_id: UUID
    memory_type: MemoryType

    # Content
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def __init__(self, **data):
        # Support entry_id as an alias for memory_id
        if "entry_id" in data and "memory_id" not in data:
            data["memory_id"] = data.pop("entry_id")
        super().__init__(**data)

    @property
    def entry_id(self) -> UUID:
        """Alias for memory_id for backward compatibility."""
        return self.memory_id

    # Importance and relevance
    importance: MemoryImportance = Field(default=MemoryImportance.MEDIUM)
    relevance_score: float = Field(default=0.5, ge=0.0, le=1.0)
    access_count: int = Field(default=0)

    # Timing
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_accessed: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None

    # Decay
    decay_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    current_strength: float = Field(default=1.0, ge=0.0, le=1.0)

    # Relationships
    related_memories: List[UUID] = Field(default_factory=list)
    tags: List[str] = Field(default_factory=list)

    # Embedding
    embedding: Optional[List[float]] = None

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat(),
            UUID: lambda v: str(v),
        }

    def update_access(self) -> None:
        """Update access statistics."""
        self.access_count += 1
        self.last_accessed = datetime.utcnow()

    def apply_decay(self, time_delta_hours: float) -> None:
        """Apply decay to memory strength."""
        if self.decay_rate > 0:
            decay = self.decay_rate * (time_delta_hours / 24.0)
            self.current_strength = max(0.0, self.current_strength - decay)

    def is_expired(self) -> bool:
        """Check if memory has expired."""
        if self.expires_at:
            return datetime.utcnow() > self.expires_at
        return False

    def should_consolidate(self) -> bool:
        """Check if memory should be consolidated."""
        # Consolidate if accessed frequently
        return self.access_count > 10 and self.importance in [
            MemoryImportance.HIGH,
            MemoryImportance.CRITICAL,
        ]


class MemoryQuery(BaseModel):
    """Query for memory retrieval."""

    query_text: str = ""  # Default to empty string for non-text queries
    memory_types: List[MemoryType] = Field(default_factory=list)
    agent_id: Optional[UUID] = None
    min_importance: Optional[MemoryImportance] = None
    min_relevance: float = Field(default=0.0)
    max_results: int = Field(default=10)
    time_range_start: Optional[datetime] = None
    time_range_end: Optional[datetime] = None
    tags: List[str] = Field(default_factory=list)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    def __init__(self, **data):
        # Support singular memory_type for convenience
        if "memory_type" in data and "memory_types" not in data:
            data["memory_types"] = [data.pop("memory_type")]
        super().__init__(**data)


class MemorySearchResult(BaseModel):
    """Result from memory search."""

    memory: MemoryEntry
    relevance_score: float
    rank: int

    # Convenience properties for accessing memory attributes
    @property
    def content(self) -> str:
        """Get content from memory entry."""
        return self.memory.content

    @property
    def memory_type(self) -> MemoryType:
        """Get memory type from memory entry."""
        return self.memory.memory_type

    @property
    def importance(self) -> MemoryImportance:
        """Get importance from memory entry."""
        return self.memory.importance

    @property
    def entry_id(self) -> str:
        """Get memory ID from memory entry as string (for consistency with store())."""
        return str(self.memory.memory_id)

    @property
    def agent_id(self) -> UUID:
        """Get agent ID from memory entry."""
        return self.memory.agent_id

    @property
    def tags(self) -> List[str]:
        """Get tags from memory entry."""
        return self.memory.tags

    @property
    def metadata(self) -> Dict[str, Any]:
        """Get metadata from memory entry."""
        return self.memory.metadata

    @property
    def timestamp(self) -> datetime:
        """Get creation timestamp from memory entry."""
        return self.memory.created_at

    @property
    def created_at(self) -> datetime:
        """Get creation timestamp from memory entry."""
        return self.memory.created_at


class BaseMemory(ABC):
    """
    Abstract base class for memory implementations.
    """

    @abstractmethod
    async def store(self, entry: MemoryEntry) -> str:
        """
        Store a memory entry.

        Args:
            entry: Memory entry to store

        Returns:
            Memory ID
        """
        pass

    @abstractmethod
    async def retrieve(self, memory_id: UUID) -> Optional[MemoryEntry]:
        """
        Retrieve a memory by ID.

        Args:
            memory_id: ID of the memory

        Returns:
            Memory entry if found
        """
        pass

    @abstractmethod
    async def search(self, query: MemoryQuery) -> List[MemorySearchResult]:
        """
        Search for memories.

        Args:
            query: Search query

        Returns:
            List of matching memories with relevance scores
        """
        pass

    @abstractmethod
    async def delete(self, memory_id: UUID) -> bool:
        """
        Delete a memory.

        Args:
            memory_id: ID of the memory

        Returns:
            True if deleted
        """
        pass

    @abstractmethod
    async def update(self, memory_id: UUID, updates: Dict[str, Any]) -> bool:
        """
        Update a memory entry.

        Args:
            memory_id: ID of the memory
            updates: Fields to update

        Returns:
            True if updated
        """
        pass

    @abstractmethod
    async def clear(self, agent_id: Optional[UUID] = None) -> int:
        """
        Clear memories.

        Args:
            agent_id: If provided, only clear memories for this agent

        Returns:
            Number of memories cleared
        """
        pass

    @abstractmethod
    async def consolidate(self, agent_id: UUID) -> int:
        """
        Consolidate memories for an agent.

        Args:
            agent_id: Agent ID

        Returns:
            Number of memories consolidated
        """
        pass

    @abstractmethod
    async def get_all(self, agent_id: Optional[UUID] = None) -> List[MemoryEntry]:
        """
        Get all memories, optionally filtered by agent.

        Args:
            agent_id: Optional agent ID to filter by

        Returns:
            List of memory entries
        """
        pass
