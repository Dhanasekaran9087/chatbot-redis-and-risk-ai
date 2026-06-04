"""
Episodic memory implementation with LlamaIndex.

Provides:
- Conversation history storage
- Importance scoring
- Temporal organization
- Context retrieval
- Optional PostgreSQL backend for persistence
"""

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Union
from uuid import UUID, uuid4

from llama_index.core import Document, VectorStoreIndex
from llama_index.core.schema import NodeWithScore

from typing import TYPE_CHECKING

from agentic.memory.base_memory import (
    BaseMemory,
    MemoryEntry,
    MemoryImportance,
    MemoryQuery,
    MemorySearchResult,
    MemoryType,
)
from agentic.memory.vector_store import BaseVectorStore, create_vector_store
from agentic.observability.logger import AgenticLogger

if TYPE_CHECKING:
    from agentic.memory.storage.base import StorageBackend


class EpisodicMemory(BaseMemory):
    """
    Episodic memory for storing conversation history and experiences.

    Features:
    - Temporal organization of memories
    - Importance scoring
    - Automatic decay over time
    - Context-aware retrieval
    - Optional PostgreSQL backend for persistence
    """

    def __init__(
        self,
        agent_id: Optional[UUID] = None,
        vector_store: Optional[BaseVectorStore] = None,
        default_ttl_days: int = 90,
        storage_backend: Optional["StorageBackend"] = None,
    ):
        self.logger = AgenticLogger(__name__)
        self.agent_id = agent_id or uuid4()
        self.vector_store = vector_store
        self.default_ttl_days = default_ttl_days
        self._storage_backend = storage_backend

        # In-memory storage (cache)
        self._memories: Dict[UUID, MemoryEntry] = {}

        # LlamaIndex components
        self._index: Optional[VectorStoreIndex] = None

    async def initialize(self) -> None:
        """Initialize episodic memory."""
        if not self.vector_store:
            # Use default vector store
            self.vector_store = create_vector_store("chroma")

        await self.vector_store.initialize()

        if self._storage_backend:
            await self._storage_backend.initialize()
            # Load existing entries from backend
            await self._sync_from_backend()

        self.logger.info("episodic_memory_initialized")

    async def _sync_from_backend(self) -> None:
        """Sync local cache from storage backend."""
        if not self._storage_backend:
            return

        # Lazy import converters
        from agentic.memory.storage.converters import stored_to_memory_entry

        # Load entries for this agent from backend
        stored_entries = await self._storage_backend.list_entries(
            agent_id=str(self.agent_id),
            memory_type=MemoryType.EPISODIC.value,
            limit=10000,
        )

        for stored in stored_entries:
            entry = stored_to_memory_entry(stored)
            self._memories[entry.memory_id] = entry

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
        Store an episodic memory.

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
                memory_type=MemoryType.EPISODIC,
                content=entry,
                metadata=metadata or {},
                importance=importance,
                tags=tags or [],
            )
        elif content is not None:
            # Keyword arguments
            memory_entry = MemoryEntry(
                agent_id=self.agent_id,
                memory_type=MemoryType.EPISODIC,
                content=content,
                metadata=metadata or {},
                importance=importance,
                tags=tags or [],
            )
        else:
            raise ValueError("Must provide either a MemoryEntry object or content parameter")

        # Set memory type
        memory_entry.memory_type = MemoryType.EPISODIC

        # Set expiration if not set
        if not memory_entry.expires_at:
            memory_entry.expires_at = datetime.utcnow() + timedelta(days=self.default_ttl_days)

        # Set decay rate based on importance
        if memory_entry.importance == MemoryImportance.CRITICAL:
            memory_entry.decay_rate = 0.01
        elif memory_entry.importance == MemoryImportance.HIGH:
            memory_entry.decay_rate = 0.05
        elif memory_entry.importance == MemoryImportance.MEDIUM:
            memory_entry.decay_rate = 0.1
        else:
            memory_entry.decay_rate = 0.2

        # Store in local cache
        self._memories[memory_entry.memory_id] = memory_entry

        # Sync to storage backend
        await self._sync_to_backend(memory_entry)

        # Create LlamaIndex document
        document = Document(
            text=memory_entry.content,
            metadata={
                "memory_id": str(memory_entry.memory_id),
                "agent_id": str(memory_entry.agent_id),
                "memory_type": memory_entry.memory_type.value,
                "importance": memory_entry.importance.value,
                "created_at": memory_entry.created_at.isoformat(),
                **memory_entry.metadata,
            },
        )

        # Add to vector store if available
        if self.vector_store and memory_entry.embedding:
            await self.vector_store.add(
                ids=[str(memory_entry.memory_id)],
                embeddings=[memory_entry.embedding],
                metadatas=[document.metadata],
            )

        self.logger.info(
            "episodic_memory_stored",
            memory_id=memory_entry.memory_id,
            agent_id=memory_entry.agent_id,
            importance=memory_entry.importance.value,
        )

        return str(memory_entry.memory_id)

    async def retrieve(self, memory_id: Union[UUID, MemoryQuery]) -> Union[Optional[MemoryEntry], List[MemorySearchResult]]:
        """
        Retrieve an episodic memory by ID or search with query.

        Args:
            memory_id: Either a UUID for direct retrieval or a MemoryQuery for search

        Returns:
            Single MemoryEntry if UUID provided, List of MemorySearchResult if query provided
        """
        # Handle MemoryQuery - delegate to search
        if isinstance(memory_id, MemoryQuery):
            return await self.search(memory_id)

        # Handle UUID - direct retrieval
        memory = self._memories.get(memory_id)

        if memory:
            # Update access statistics
            memory.update_access()

            # Apply decay
            time_delta = (datetime.utcnow() - memory.created_at).total_seconds() / 3600
            memory.apply_decay(time_delta)

        return memory

    async def search(self, query: MemoryQuery) -> List[MemorySearchResult]:
        """Search episodic memories."""
        results = []

        # Filter by memory type
        if MemoryType.EPISODIC not in query.memory_types and query.memory_types:
            return results

        # Search in-memory store
        for memory in self._memories.values():
            # Skip if expired
            if memory.is_expired():
                continue

            # Filter by agent
            if query.agent_id and memory.agent_id != query.agent_id:
                continue

            # Filter by importance
            if query.min_importance:
                importance_levels = [
                    MemoryImportance.LOW,
                    MemoryImportance.MEDIUM,
                    MemoryImportance.HIGH,
                    MemoryImportance.CRITICAL,
                ]
                min_level = importance_levels.index(query.min_importance)
                current_level = importance_levels.index(memory.importance)
                if current_level < min_level:
                    continue

            # Filter by time range
            if query.time_range_start and memory.created_at < query.time_range_start:
                continue
            if query.time_range_end and memory.created_at > query.time_range_end:
                continue

            # Filter by tags
            if query.tags and not any(tag in memory.tags for tag in query.tags):
                continue

            # Simple text matching for relevance
            relevance = self._calculate_relevance(query.query_text, memory.content)

            if relevance >= query.min_relevance:
                results.append(
                    MemorySearchResult(
                        memory=memory,
                        relevance_score=relevance * memory.current_strength,
                        rank=0,
                    )
                )

        # Sort by relevance and recency
        # For episodic memory, prioritize recent memories when relevance is similar
        if query.query_text:
            # With query text, sort by relevance
            results.sort(key=lambda x: x.relevance_score, reverse=True)
        else:
            # Without query text, sort by recency (most recent first)
            results.sort(key=lambda x: x.memory.created_at, reverse=True)

        # Assign ranks
        for i, result in enumerate(results):
            result.rank = i + 1

        # Limit results
        return results[: query.max_results]

    async def delete(self, memory_id: UUID) -> bool:
        """Delete an episodic memory."""
        if memory_id in self._memories:
            del self._memories[memory_id]

            # Delete from vector store
            if self.vector_store:
                await self.vector_store.delete([str(memory_id)])

            # Delete from storage backend
            if self._storage_backend:
                await self._storage_backend.delete(str(memory_id))

            self.logger.info("episodic_memory_deleted", memory_id=memory_id)
            return True

        return False

    async def update(self, memory_id: UUID, updates: Dict[str, Any]) -> bool:
        """Update an episodic memory."""
        memory = self._memories.get(memory_id)
        if not memory:
            return False

        # Update fields
        for key, value in updates.items():
            if hasattr(memory, key):
                setattr(memory, key, value)

        self.logger.info("episodic_memory_updated", memory_id=memory_id)
        return True

    async def clear(self, agent_id: Optional[UUID] = None) -> int:
        """Clear episodic memories."""
        if agent_id:
            # Clear for specific agent
            to_delete = [
                mid for mid, mem in self._memories.items() if mem.agent_id == agent_id
            ]
        else:
            # Clear all
            to_delete = list(self._memories.keys())

        for memory_id in to_delete:
            del self._memories[memory_id]
            if self.vector_store:
                await self.vector_store.delete([str(memory_id)])

        # Clear from storage backend
        if self._storage_backend:
            await self._storage_backend.clear(
                agent_id=str(agent_id) if agent_id else None,
                memory_type=MemoryType.EPISODIC.value,
            )

        return len(to_delete)

    async def apply_decay(self, time_delta_hours: float = 24.0) -> int:
        """
        Apply decay to all episodic memories.

        Args:
            time_delta_hours: Time delta in hours since last decay application

        Returns:
            Number of memories that were decayed
        """
        decayed_count = 0

        for memory in self._memories.values():
            if memory.decay_rate > 0:
                memory.apply_decay(time_delta_hours)
                decayed_count += 1

        self.logger.info("episodic_memory_decay_applied",
                        count=decayed_count,
                        time_delta_hours=time_delta_hours)
        return decayed_count

    async def consolidate(self, agent_id: UUID) -> int:
        """Consolidate episodic memories."""
        consolidated = 0

        # Find memories to consolidate
        for memory in list(self._memories.values()):
            if memory.agent_id != agent_id:
                continue

            if memory.should_consolidate():
                # Upgrade importance
                if memory.importance != MemoryImportance.CRITICAL:
                    importance_levels = [
                        MemoryImportance.LOW,
                        MemoryImportance.MEDIUM,
                        MemoryImportance.HIGH,
                        MemoryImportance.CRITICAL,
                    ]
                    current_idx = importance_levels.index(memory.importance)
                    if current_idx < len(importance_levels) - 1:
                        memory.importance = importance_levels[current_idx + 1]
                        consolidated += 1

                # Reduce decay rate
                memory.decay_rate = max(0.01, memory.decay_rate * 0.5)

        self.logger.info("episodic_memories_consolidated", count=consolidated, agent_id=agent_id)
        return consolidated

    def _calculate_relevance(self, query: str, content: str) -> float:
        """Calculate relevance score (simple implementation)."""
        query_lower = query.lower()
        content_lower = content.lower()

        # Simple keyword matching
        query_words = set(query_lower.split())
        content_words = set(content_lower.split())

        if not query_words:
            return 0.0

        intersection = query_words & content_words
        return len(intersection) / len(query_words)

    async def get_recent_memories(
        self,
        agent_id: UUID,
        limit: int = 10,
        time_window_hours: int = 24,
    ) -> List[MemoryEntry]:
        """Get recent memories for an agent."""
        cutoff_time = datetime.utcnow() - timedelta(hours=time_window_hours)

        recent = [
            mem
            for mem in self._memories.values()
            if mem.agent_id == agent_id and mem.created_at >= cutoff_time
        ]

        # Sort by creation time (newest first)
        recent.sort(key=lambda x: x.created_at, reverse=True)

        return recent[:limit]

    async def get_important_memories(
        self,
        agent_id: UUID,
        min_importance: MemoryImportance = MemoryImportance.HIGH,
        limit: int = 10,
    ) -> List[MemoryEntry]:
        """Get important memories for an agent."""
        importance_levels = [
            MemoryImportance.LOW,
            MemoryImportance.MEDIUM,
            MemoryImportance.HIGH,
            MemoryImportance.CRITICAL,
        ]
        min_level = importance_levels.index(min_importance)

        important = [
            mem
            for mem in self._memories.values()
            if mem.agent_id == agent_id
            and importance_levels.index(mem.importance) >= min_level
        ]

        # Sort by importance and strength
        important.sort(
            key=lambda x: (
                importance_levels.index(x.importance),
                x.current_strength,
            ),
            reverse=True,
        )

        return important[:limit]

    async def get_all(self, agent_id: Optional[UUID] = None) -> List[MemoryEntry]:
        """
        Get all memories, optionally filtered by agent.

        Args:
            agent_id: Optional agent ID to filter by

        Returns:
            List of memory entries
        """
        if agent_id:
            return [m for m in self._memories.values() if m.agent_id == agent_id]
        return list(self._memories.values())
