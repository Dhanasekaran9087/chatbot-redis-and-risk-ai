"""
Working memory implementation.

Provides:
- Context window management
- Short-term active information
- FIFO buffer with importance override
- Fast access for current task
- Optional Redis backend for persistence
"""

from collections import deque
from datetime import datetime
from typing import Any, Dict, List, Optional, Union
from uuid import UUID, uuid4

from typing import TYPE_CHECKING

from agentic.memory.base_memory import (
    BaseMemory,
    MemoryEntry,
    MemoryImportance,
    MemoryQuery,
    MemorySearchResult,
    MemoryType,
)
from agentic.observability.logger import AgenticLogger

if TYPE_CHECKING:
    from agentic.memory.storage.base import StorageBackend


class WorkingMemory(BaseMemory):
    """
    Working memory for short-term, active information.

    Features:
    - Limited capacity (context window)
    - FIFO eviction with importance override
    - Fast access for current task context
    - Automatic overflow to episodic memory
    - Optional Redis backend for distributed access
    """

    def __init__(
        self,
        agent_id: Optional[UUID] = None,
        capacity: int = 10,
        overflow_handler: Optional[BaseMemory] = None,
        storage_backend: Optional["StorageBackend"] = None,
    ):
        self.logger = AgenticLogger(__name__)
        self.agent_id = agent_id or uuid4()
        self.capacity = capacity
        self.overflow_handler = overflow_handler
        self._storage_backend = storage_backend

        # Use deque for efficient FIFO (local cache)
        self._buffer: deque[MemoryEntry] = deque(maxlen=capacity)
        self._memory_map: Dict[UUID, MemoryEntry] = {}
        # Also expose as _memories for compatibility
        self._memories = self._memory_map

    async def initialize(self) -> None:
        """Initialize working memory."""
        if self._storage_backend:
            await self._storage_backend.initialize()
            # Load existing entries from backend
            await self._sync_from_backend()
        self.logger.info("working_memory_initialized", capacity=self.capacity)

    async def _sync_from_backend(self) -> None:
        """Sync local cache from storage backend."""
        if not self._storage_backend:
            return

        # Lazy import converters
        from agentic.memory.storage.converters import stored_to_memory_entry

        # Load entries for this agent from backend
        stored_entries = await self._storage_backend.list_entries(
            agent_id=str(self.agent_id),
            memory_type=MemoryType.WORKING.value,
            limit=self.capacity,
        )

        for stored in stored_entries:
            entry = stored_to_memory_entry(stored)
            self._buffer.append(entry)
            self._memory_map[entry.memory_id] = entry

    async def _sync_to_backend(self, entry: MemoryEntry) -> None:
        """Sync an entry to the storage backend."""
        if not self._storage_backend:
            return

        # Lazy import converters
        from agentic.memory.storage.converters import memory_entry_to_stored

        stored = memory_entry_to_stored(entry)
        await self._storage_backend.store(stored)

    async def store(
        self,
        entry: Optional[Union[MemoryEntry, str]] = None,
        content: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        importance: MemoryImportance = MemoryImportance.MEDIUM,
        tags: Optional[List[str]] = None,
        **kwargs
    ) -> str:
        """
        Store in working memory.

        Can be called either with a MemoryEntry object:
            await store(MemoryEntry(...))
        Or with keyword arguments:
            await store(content="...", importance=MemoryImportance.HIGH)
        """
        # Handle both API styles
        if isinstance(entry, MemoryEntry):
            # Direct MemoryEntry object
            memory_entry = entry
        elif isinstance(entry, str):
            # First positional argument is content (convenience)
            memory_entry = MemoryEntry(
                agent_id=self.agent_id,
                memory_type=MemoryType.WORKING,
                content=entry,
                metadata=metadata or {},
                importance=importance,
                tags=tags or [],
            )
        elif content is not None:
            # Keyword arguments
            memory_entry = MemoryEntry(
                agent_id=self.agent_id,
                memory_type=MemoryType.WORKING,
                content=content,
                metadata=metadata or {},
                importance=importance,
                tags=tags or [],
            )
        else:
            raise ValueError("Must provide either a MemoryEntry object or content parameter")

        memory_entry.memory_type = MemoryType.WORKING

        # Check if buffer is full
        if len(self._buffer) >= self.capacity:
            # Evict least important or oldest
            evicted = self._evict_entry()

            # Move to overflow handler if available
            if evicted and self.overflow_handler:
                evicted.memory_type = MemoryType.EPISODIC
                await self.overflow_handler.store(evicted)

        # Add to buffer
        self._buffer.append(memory_entry)
        self._memory_map[memory_entry.memory_id] = memory_entry

        # Sync to storage backend
        await self._sync_to_backend(memory_entry)

        self.logger.info(
            "working_memory_stored",
            memory_id=memory_entry.memory_id,
            buffer_size=len(self._buffer),
        )

        return str(memory_entry.memory_id)

    async def retrieve(self, memory_id: Union[UUID, MemoryQuery]) -> Union[Optional[MemoryEntry], List[MemorySearchResult]]:
        """
        Retrieve a working memory by ID or search with query.

        Args:
            memory_id: Either a UUID for direct retrieval or a MemoryQuery for search

        Returns:
            Single MemoryEntry if UUID provided, List of MemorySearchResult if query provided
        """
        # Handle MemoryQuery - delegate to search
        if isinstance(memory_id, MemoryQuery):
            return await self.search(memory_id)

        # Handle UUID - direct retrieval
        memory = self._memory_map.get(memory_id)

        if memory:
            memory.update_access()

        return memory

    async def search(self, query: MemoryQuery) -> List[MemorySearchResult]:
        """Search working memory."""
        results = []

        # Filter by memory type
        if MemoryType.WORKING not in query.memory_types and query.memory_types:
            return results

        for memory in self._buffer:
            # Filter by agent
            if query.agent_id and memory.agent_id != query.agent_id:
                continue

            # Simple relevance calculation
            relevance = self._calculate_relevance(query.query_text, memory.content)

            if relevance >= query.min_relevance:
                results.append(
                    MemorySearchResult(
                        memory=memory,
                        relevance_score=relevance,
                        rank=0,
                    )
                )

        # Sort by relevance
        results.sort(key=lambda x: x.relevance_score, reverse=True)

        for i, result in enumerate(results):
            result.rank = i + 1

        return results[: query.max_results]

    async def delete(self, memory_id: UUID) -> bool:
        """Delete from working memory."""
        if memory_id in self._memory_map:
            memory = self._memory_map[memory_id]
            self._buffer.remove(memory)
            del self._memory_map[memory_id]

            # Delete from storage backend
            if self._storage_backend:
                await self._storage_backend.delete(str(memory_id))

            self.logger.info("working_memory_deleted", memory_id=memory_id)
            return True

        return False

    async def update(self, memory_id: UUID, updates: Dict[str, Any]) -> bool:
        """Update working memory entry."""
        memory = self._memory_map.get(memory_id)
        if not memory:
            return False

        for key, value in updates.items():
            if hasattr(memory, key):
                setattr(memory, key, value)

        return True

    async def clear(self, agent_id: Optional[UUID] = None) -> int:
        """Clear working memory."""
        if agent_id:
            # Clear for specific agent
            to_remove = [m for m in self._buffer if m.agent_id == agent_id]
            for memory in to_remove:
                self._buffer.remove(memory)
                del self._memory_map[memory.memory_id]
            count = len(to_remove)
        else:
            # Clear all
            count = len(self._buffer)
            self._buffer.clear()
            self._memory_map.clear()

        # Clear from storage backend
        if self._storage_backend:
            await self._storage_backend.clear(
                agent_id=str(agent_id) if agent_id else None,
                memory_type=MemoryType.WORKING.value,
            )

        return count

    async def consolidate(self, agent_id: UUID) -> int:
        """
        Consolidate working memory.
        Move important items to long-term storage.
        """
        consolidated = 0

        if not self.overflow_handler:
            return consolidated

        # Find important items to move to long-term
        to_consolidate = [
            m
            for m in self._buffer
            if m.agent_id == agent_id
            and m.importance
            in [MemoryImportance.HIGH, MemoryImportance.CRITICAL]
        ]

        for memory in to_consolidate:
            # Change type to episodic or semantic
            memory.memory_type = MemoryType.EPISODIC
            await self.overflow_handler.store(memory)
            consolidated += 1

        self.logger.info(
            "working_memory_consolidated",
            count=consolidated,
            agent_id=agent_id,
        )

        return consolidated

    def _evict_entry(self) -> Optional[MemoryEntry]:
        """Evict an entry using importance-aware FIFO."""
        if not self._buffer:
            return None

        # Find lowest importance entries
        low_importance = [
            m
            for m in self._buffer
            if m.importance in [MemoryImportance.LOW, MemoryImportance.MEDIUM]
        ]

        if low_importance:
            # Evict oldest low importance
            evicted = low_importance[0]
        else:
            # Evict oldest regardless of importance
            evicted = self._buffer[0]

        self._buffer.remove(evicted)
        del self._memory_map[evicted.memory_id]

        self.logger.info(
            "working_memory_evicted",
            memory_id=evicted.memory_id,
            importance=evicted.importance.value,
        )

        return evicted

    def _calculate_relevance(self, query: str, content: str) -> float:
        """Calculate relevance score."""
        query_lower = query.lower()
        content_lower = content.lower()

        query_words = set(query_lower.split())
        content_words = set(content_lower.split())

        if not query_words:
            return 0.0

        intersection = query_words & content_words
        return len(intersection) / len(query_words)

    def get_buffer_contents(self) -> List[MemoryEntry]:
        """Get all entries in the working memory buffer."""
        return list(self._buffer)

    def get_capacity_info(self) -> Dict[str, Any]:
        """Get capacity information."""
        return {
            "capacity": self.capacity,
            "current_size": len(self._buffer),
            "available": self.capacity - len(self._buffer),
            "utilization": len(self._buffer) / self.capacity if self.capacity > 0 else 0,
        }

    async def prioritize(self, memory_id: UUID) -> bool:
        """Move a memory to the front of the buffer (most recent)."""
        memory = self._memory_map.get(memory_id)
        if not memory:
            return False

        # Remove and re-add to make it most recent
        self._buffer.remove(memory)
        self._buffer.append(memory)

        self.logger.info("working_memory_prioritized", memory_id=memory_id)
        return True

    async def get_all(self, agent_id: Optional[UUID] = None) -> List[MemoryEntry]:
        """
        Get all memories, optionally filtered by agent.

        Args:
            agent_id: Optional agent ID to filter by

        Returns:
            List of memory entries
        """
        if agent_id:
            return [m for m in self._buffer if m.agent_id == agent_id]
        return list(self._buffer)
