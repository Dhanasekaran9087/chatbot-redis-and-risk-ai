"""
In-memory storage backend.

Provides fast, non-persistent storage for testing and development.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
import asyncio

from agentic.memory.storage.base import StorageBackend, StorageConfig, StoredEntry
from agentic.observability.logger import AgenticLogger


class InMemoryBackend(StorageBackend):
    """
    In-memory storage backend.

    Features:
    - Fast read/write operations
    - No external dependencies
    - Perfect for testing and development
    - Data lost on shutdown
    """

    def __init__(self, config: StorageConfig = None):
        super().__init__(config or StorageConfig())
        self.logger = AgenticLogger(__name__)
        self._storage: Dict[str, StoredEntry] = {}
        self._lock = asyncio.Lock()

    async def initialize(self) -> None:
        """Initialize the in-memory storage."""
        self._initialized = True
        self.logger.info("in_memory_backend_initialized")

    async def shutdown(self) -> None:
        """Shutdown the in-memory storage."""
        async with self._lock:
            self._storage.clear()
        self._initialized = False
        self.logger.info("in_memory_backend_shutdown")

    async def store(self, entry: StoredEntry) -> bool:
        """Store a memory entry."""
        async with self._lock:
            self._storage[entry.id] = entry
            return True

    async def retrieve(self, entry_id: str) -> Optional[StoredEntry]:
        """Retrieve a memory entry by ID."""
        return self._storage.get(entry_id)

    async def delete(self, entry_id: str) -> bool:
        """Delete a memory entry."""
        async with self._lock:
            if entry_id in self._storage:
                del self._storage[entry_id]
                return True
            return False

    async def list_entries(
        self,
        agent_id: Optional[str] = None,
        memory_type: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[StoredEntry]:
        """List memory entries with optional filtering."""
        entries = list(self._storage.values())

        # Filter by agent_id
        if agent_id:
            entries = [e for e in entries if e.agent_id == agent_id]

        # Filter by memory_type
        if memory_type:
            entries = [e for e in entries if e.memory_type == memory_type]

        # Sort by created_at descending
        entries.sort(key=lambda e: e.created_at, reverse=True)

        # Apply pagination
        return entries[offset : offset + limit]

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
        """Search for memory entries."""
        entries = list(self._storage.values())
        results = []

        query_lower = query.lower() if query else ""

        for entry in entries:
            # Filter by agent_id
            if agent_id and entry.agent_id != agent_id:
                continue

            # Filter by memory_type
            if memory_type and entry.memory_type != memory_type:
                continue

            # Filter by tags
            if tags:
                if not any(tag in entry.tags for tag in tags):
                    continue

            # Filter by metadata
            if metadata_filter:
                match = True
                for key, value in metadata_filter.items():
                    if entry.metadata.get(key) != value:
                        match = False
                        break
                if not match:
                    continue

            # Calculate simple text relevance
            relevance = 0.0
            if query_lower:
                content_lower = entry.content.lower()
                if query_lower in content_lower:
                    relevance = 0.8
                elif any(word in content_lower for word in query_lower.split()):
                    relevance = 0.5
                else:
                    continue  # No match
            else:
                relevance = entry.relevance_score

            # Filter by min_relevance
            if relevance < min_relevance:
                continue

            # Create a copy with updated relevance
            result = entry.model_copy()
            result.relevance_score = relevance
            results.append(result)

        # Sort by relevance descending
        results.sort(key=lambda e: e.relevance_score, reverse=True)

        return results[:limit]

    async def count(
        self,
        agent_id: Optional[str] = None,
        memory_type: Optional[str] = None,
    ) -> int:
        """Count entries matching criteria."""
        entries = list(self._storage.values())

        if agent_id:
            entries = [e for e in entries if e.agent_id == agent_id]

        if memory_type:
            entries = [e for e in entries if e.memory_type == memory_type]

        return len(entries)

    async def clear(
        self,
        agent_id: Optional[str] = None,
        memory_type: Optional[str] = None,
    ) -> int:
        """Clear entries matching criteria."""
        async with self._lock:
            if agent_id is None and memory_type is None:
                count = len(self._storage)
                self._storage.clear()
                return count

            to_delete = []
            for entry_id, entry in self._storage.items():
                if agent_id and entry.agent_id != agent_id:
                    continue
                if memory_type and entry.memory_type != memory_type:
                    continue
                to_delete.append(entry_id)

            for entry_id in to_delete:
                del self._storage[entry_id]

            return len(to_delete)

    async def update_access(self, entry_id: str) -> bool:
        """Update access statistics for an entry."""
        async with self._lock:
            if entry_id in self._storage:
                entry = self._storage[entry_id]
                entry.access_count += 1
                entry.last_accessed = datetime.utcnow()
                return True
            return False

    async def get_statistics(self) -> Dict[str, Any]:
        """Get storage statistics."""
        entries = list(self._storage.values())

        # Count by type
        by_type: Dict[str, int] = {}
        for entry in entries:
            by_type[entry.memory_type] = by_type.get(entry.memory_type, 0) + 1

        # Count by agent
        by_agent: Dict[str, int] = {}
        for entry in entries:
            by_agent[entry.agent_id] = by_agent.get(entry.agent_id, 0) + 1

        return {
            "backend": "memory",
            "total_entries": len(entries),
            "by_type": by_type,
            "by_agent": by_agent,
            "initialized": self._initialized,
        }

    async def store_batch(self, entries: List[StoredEntry]) -> int:
        """Store multiple entries efficiently."""
        async with self._lock:
            for entry in entries:
                self._storage[entry.id] = entry
            return len(entries)

    async def delete_batch(self, entry_ids: List[str]) -> int:
        """Delete multiple entries efficiently."""
        async with self._lock:
            count = 0
            for entry_id in entry_ids:
                if entry_id in self._storage:
                    del self._storage[entry_id]
                    count += 1
            return count
