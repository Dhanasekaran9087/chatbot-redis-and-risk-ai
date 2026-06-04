"""
Abstract base class for storage backends.

Defines the interface that all storage backends must implement.
"""

from abc import ABC, abstractmethod
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Set
from uuid import UUID

from pydantic import BaseModel, Field


class StorageType(str, Enum):
    """Supported storage backend types."""

    MEMORY = "memory"  # In-memory (for testing)
    REDIS = "redis"  # Redis (fast, ephemeral)
    POSTGRES = "postgres"  # PostgreSQL (persistent)


class StorageConfig(BaseModel):
    """Configuration for storage backends."""

    # Redis settings
    redis_url: str = "redis://localhost:6379/0"
    redis_prefix: str = "memory:"
    redis_ttl_seconds: Optional[int] = None  # None = no expiry

    # PostgreSQL settings
    postgres_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/agentic_framework"
    postgres_pool_size: int = 5
    postgres_max_overflow: int = 10

    # Common settings
    serialization_format: str = "json"  # json or msgpack
    compression_enabled: bool = False
    batch_size: int = 100


class StoredEntry(BaseModel):
    """Serializable storage entry."""

    id: str  # UUID as string
    agent_id: str
    memory_type: str
    content: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    importance: str = "medium"
    relevance_score: float = 0.5
    access_count: int = 0
    tags: List[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    last_accessed: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None
    decay_rate: float = 0.0
    current_strength: float = 1.0
    embedding: Optional[List[float]] = None
    related_memories: List[str] = Field(default_factory=list)

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat(),
            UUID: lambda v: str(v),
        }


class StorageBackend(ABC):
    """
    Abstract base class for storage backends.

    All storage implementations must inherit from this class
    and implement the required methods.
    """

    def __init__(self, config: StorageConfig):
        self.config = config
        self._initialized = False

    @abstractmethod
    async def initialize(self) -> None:
        """Initialize the storage backend (connect to database, etc.)."""
        pass

    @abstractmethod
    async def shutdown(self) -> None:
        """Shutdown the storage backend (close connections, etc.)."""
        pass

    @abstractmethod
    async def store(self, entry: StoredEntry) -> bool:
        """
        Store a memory entry.

        Args:
            entry: The entry to store

        Returns:
            True if stored successfully
        """
        pass

    @abstractmethod
    async def retrieve(self, entry_id: str) -> Optional[StoredEntry]:
        """
        Retrieve a memory entry by ID.

        Args:
            entry_id: The entry ID to retrieve

        Returns:
            The entry if found, None otherwise
        """
        pass

    @abstractmethod
    async def delete(self, entry_id: str) -> bool:
        """
        Delete a memory entry.

        Args:
            entry_id: The entry ID to delete

        Returns:
            True if deleted successfully
        """
        pass

    @abstractmethod
    async def list_entries(
        self,
        agent_id: Optional[str] = None,
        memory_type: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[StoredEntry]:
        """
        List memory entries with optional filtering.

        Args:
            agent_id: Filter by agent ID
            memory_type: Filter by memory type
            limit: Maximum entries to return
            offset: Number of entries to skip

        Returns:
            List of matching entries
        """
        pass

    @abstractmethod
    async def search(
        self,
        query: str,
        agent_id: Optional[str] = None,
        memory_type: Optional[str] = None,
        tags: Optional[List[str]] = None,
        metadata_filter: Optional[Dict[str, Any]] = None,
        min_relevance: float = 0.0,
        limit: int = 10,
    ) -> List[StoredEntry]:
        """
        Search for memory entries.

        Args:
            query: Search query text
            agent_id: Filter by agent ID
            memory_type: Filter by memory type
            tags: Filter by tags
            metadata_filter: Filter by metadata fields
            min_relevance: Minimum relevance score
            limit: Maximum results

        Returns:
            List of matching entries sorted by relevance
        """
        pass

    @abstractmethod
    async def count(
        self,
        agent_id: Optional[str] = None,
        memory_type: Optional[str] = None,
    ) -> int:
        """
        Count entries matching criteria.

        Args:
            agent_id: Filter by agent ID
            memory_type: Filter by memory type

        Returns:
            Count of matching entries
        """
        pass

    @abstractmethod
    async def clear(
        self,
        agent_id: Optional[str] = None,
        memory_type: Optional[str] = None,
    ) -> int:
        """
        Clear entries matching criteria.

        Args:
            agent_id: Filter by agent ID (None = all agents)
            memory_type: Filter by memory type (None = all types)

        Returns:
            Number of entries deleted
        """
        pass

    @abstractmethod
    async def update_access(self, entry_id: str) -> bool:
        """
        Update access statistics for an entry.

        Args:
            entry_id: The entry ID

        Returns:
            True if updated successfully
        """
        pass

    @abstractmethod
    async def get_statistics(self) -> Dict[str, Any]:
        """
        Get storage statistics.

        Returns:
            Dictionary with storage statistics
        """
        pass

    # Optional batch operations with default implementations

    async def store_batch(self, entries: List[StoredEntry]) -> int:
        """
        Store multiple entries.

        Args:
            entries: List of entries to store

        Returns:
            Number of entries stored successfully
        """
        count = 0
        for entry in entries:
            if await self.store(entry):
                count += 1
        return count

    async def retrieve_batch(self, entry_ids: List[str]) -> List[StoredEntry]:
        """
        Retrieve multiple entries by ID.

        Args:
            entry_ids: List of entry IDs

        Returns:
            List of found entries
        """
        entries = []
        for entry_id in entry_ids:
            entry = await self.retrieve(entry_id)
            if entry:
                entries.append(entry)
        return entries

    async def delete_batch(self, entry_ids: List[str]) -> int:
        """
        Delete multiple entries.

        Args:
            entry_ids: List of entry IDs to delete

        Returns:
            Number of entries deleted
        """
        count = 0
        for entry_id in entry_ids:
            if await self.delete(entry_id):
                count += 1
        return count

    # Health check
    async def health_check(self) -> bool:
        """
        Check if the storage backend is healthy.

        Returns:
            True if healthy
        """
        return self._initialized
