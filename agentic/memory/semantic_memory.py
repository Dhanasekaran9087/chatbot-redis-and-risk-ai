"""
Semantic memory implementation with LlamaIndex.

Provides:
- Long-term knowledge storage
- Fact and concept storage
- Knowledge decay and reinforcement
- Semantic search
- Optional PostgreSQL backend for persistence
"""

from datetime import datetime, timedelta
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
from agentic.memory.vector_store import BaseVectorStore, create_vector_store
from agentic.observability.logger import AgenticLogger

if TYPE_CHECKING:
    from agentic.memory.storage.base import StorageBackend


class SemanticMemory(BaseMemory):
    """
    Semantic memory for long-term knowledge storage.

    Features:
    - Fact and concept storage
    - Knowledge reinforcement through access
    - Decay over time for unused knowledge
    - Semantic similarity search
    - Optional PostgreSQL backend for persistence
    """

    def __init__(
        self,
        agent_id: Optional[UUID] = None,
        vector_store: Optional[BaseVectorStore] = None,
        decay_rate: float = 0.01,  # Slower decay for long-term knowledge
        storage_backend: Optional["StorageBackend"] = None,
    ):
        self.logger = AgenticLogger(__name__)
        self.agent_id = agent_id or uuid4()
        self.vector_store = vector_store
        self.decay_rate = decay_rate
        self._storage_backend = storage_backend

        # In-memory storage (cache)
        self._memories: Dict[UUID, MemoryEntry] = {}

    async def initialize(self) -> None:
        """Initialize semantic memory."""
        if not self.vector_store:
            self.vector_store = create_vector_store("chroma")

        await self.vector_store.initialize()

        if self._storage_backend:
            await self._storage_backend.initialize()
            # Load existing entries from backend
            await self._sync_from_backend()

        self.logger.info("semantic_memory_initialized")

    async def _sync_from_backend(self) -> None:
        """Sync local cache from storage backend."""
        if not self._storage_backend:
            return

        # Lazy import converters
        from agentic.memory.storage.converters import stored_to_memory_entry

        # Load entries for this agent from backend
        stored_entries = await self._storage_backend.list_entries(
            agent_id=str(self.agent_id),
            memory_type=MemoryType.SEMANTIC.value,
            limit=10000,  # Semantic memory can have many entries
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
        Store a semantic memory (fact or concept).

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
                memory_type=MemoryType.SEMANTIC,
                content=entry,
                metadata=metadata or {},
                importance=importance,
                tags=tags or [],
            )
        elif content is not None:
            # Keyword arguments
            memory_entry = MemoryEntry(
                agent_id=self.agent_id,
                memory_type=MemoryType.SEMANTIC,
                content=content,
                metadata=metadata or {},
                importance=importance,
                tags=tags or [],
            )
        else:
            raise ValueError("Must provide either a MemoryEntry object or content parameter")

        memory_entry.memory_type = MemoryType.SEMANTIC

        # Semantic memories have longer decay
        memory_entry.decay_rate = self.decay_rate

        # No expiration for semantic memories by default
        if not memory_entry.expires_at:
            memory_entry.expires_at = None

        # Store in local cache
        self._memories[memory_entry.memory_id] = memory_entry

        # Sync to storage backend
        await self._sync_to_backend(memory_entry)

        # Add to vector store
        if self.vector_store and memory_entry.embedding:
            await self.vector_store.add(
                ids=[str(memory_entry.memory_id)],
                embeddings=[memory_entry.embedding],
                metadatas=[
                    {
                        "memory_id": str(memory_entry.memory_id),
                        "agent_id": str(memory_entry.agent_id),
                        "memory_type": memory_entry.memory_type.value,
                        "content": memory_entry.content,
                        **memory_entry.metadata,
                    }
                ],
            )

        self.logger.info(
            "semantic_memory_stored",
            memory_id=memory_entry.memory_id,
            agent_id=memory_entry.agent_id,
        )

        return str(memory_entry.memory_id)

    async def retrieve(self, memory_id: Union[UUID, MemoryQuery]) -> Union[Optional[MemoryEntry], List[MemorySearchResult]]:
        """
        Retrieve a semantic memory by ID or search with query.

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
            # Reinforce knowledge through access
            memory.update_access()
            memory.current_strength = min(1.0, memory.current_strength + 0.1)

            # Reduce decay rate for frequently accessed knowledge
            if memory.access_count > 5:
                memory.decay_rate = max(0.001, memory.decay_rate * 0.9)

        return memory

    async def search(self, query: MemoryQuery) -> List[MemorySearchResult]:
        """Search semantic memories."""
        results = []

        # Filter by memory type
        if MemoryType.SEMANTIC not in query.memory_types and query.memory_types:
            return results

        for memory in self._memories.values():
            # Filter by agent
            if query.agent_id and memory.agent_id != query.agent_id:
                continue

            # Filter by tags
            if query.tags and not any(tag in memory.tags for tag in query.tags):
                continue

            # Filter by metadata
            if query.metadata:
                match = True
                for key, value in query.metadata.items():
                    if memory.metadata.get(key) != value:
                        match = False
                        break
                if not match:
                    continue

            # Check strength threshold
            if memory.current_strength < 0.1:
                continue

            # Calculate relevance
            relevance = self._calculate_semantic_relevance(query.query_text, memory.content)

            if relevance >= query.min_relevance:
                results.append(
                    MemorySearchResult(
                        memory=memory,
                        relevance_score=relevance * memory.current_strength,
                        rank=0,
                    )
                )

        # Sort by relevance
        results.sort(key=lambda x: x.relevance_score, reverse=True)

        # Assign ranks
        for i, result in enumerate(results):
            result.rank = i + 1

        return results[: query.max_results]

    async def delete(self, memory_id: UUID) -> bool:
        """Delete a semantic memory."""
        if memory_id in self._memories:
            del self._memories[memory_id]

            if self.vector_store:
                await self.vector_store.delete([str(memory_id)])

            # Delete from storage backend
            if self._storage_backend:
                await self._storage_backend.delete(str(memory_id))

            self.logger.info("semantic_memory_deleted", memory_id=memory_id)
            return True

        return False

    async def update(self, memory_id: UUID, updates: Dict[str, Any]) -> bool:
        """Update a semantic memory."""
        memory = self._memories.get(memory_id)
        if not memory:
            return False

        for key, value in updates.items():
            if hasattr(memory, key):
                setattr(memory, key, value)

        return True

    async def clear(self, agent_id: Optional[UUID] = None) -> int:
        """Clear semantic memories."""
        if agent_id:
            to_delete = [
                mid for mid, mem in self._memories.items() if mem.agent_id == agent_id
            ]
        else:
            to_delete = list(self._memories.keys())

        for memory_id in to_delete:
            del self._memories[memory_id]
            if self.vector_store:
                await self.vector_store.delete([str(memory_id)])

        # Clear from storage backend
        if self._storage_backend:
            await self._storage_backend.clear(
                agent_id=str(agent_id) if agent_id else None,
                memory_type=MemoryType.SEMANTIC.value,
            )

        return len(to_delete)

    async def reinforce(self, memory_id: Union[UUID, str], strength_boost: float = 0.2) -> bool:
        """
        Reinforce a semantic memory, making it stronger and more resistant to decay.

        Args:
            memory_id: ID of the memory to reinforce (UUID or string)
            strength_boost: Amount to boost the memory strength (default: 0.2)

        Returns:
            True if memory was reinforced, False if not found
        """
        # Convert string to UUID if needed
        if isinstance(memory_id, str):
            memory_id = UUID(memory_id)

        memory = self._memories.get(memory_id)
        if not memory:
            return False

        # Boost strength
        memory.current_strength = min(1.0, memory.current_strength + strength_boost)

        # Reduce decay rate
        memory.decay_rate = max(0.001, memory.decay_rate * 0.8)

        # Update access stats
        memory.update_access()

        self.logger.info("semantic_memory_reinforced",
                        memory_id=memory_id,
                        new_strength=memory.current_strength)
        return True

    async def consolidate(self, agent_id: Optional[UUID] = None) -> int:
        """Consolidate semantic memories."""
        consolidated = 0

        # Find related memories to merge
        if agent_id:
            memories = [m for m in self._memories.values() if m.agent_id == agent_id]
        else:
            memories = list(self._memories.values())

        # Group by similarity (simplified)
        for i, mem1 in enumerate(memories):
            for mem2 in memories[i + 1 :]:
                similarity = self._calculate_semantic_relevance(mem1.content, mem2.content)

                if similarity > 0.8:
                    # Merge memories
                    mem1.content = f"{mem1.content} {mem2.content}"
                    mem1.current_strength = max(mem1.current_strength, mem2.current_strength)
                    mem1.access_count += mem2.access_count

                    # Add related memory link
                    if mem2.memory_id not in mem1.related_memories:
                        mem1.related_memories.append(mem2.memory_id)

                    consolidated += 1

        self.logger.info("semantic_memories_consolidated", count=consolidated, agent_id=agent_id)
        return consolidated

    def _calculate_semantic_relevance(self, query: str, content: str) -> float:
        """Calculate semantic relevance (simplified)."""
        # In production, use actual semantic similarity with embeddings
        query_lower = query.lower()
        content_lower = content.lower()

        query_words = set(query_lower.split())
        content_words = set(content_lower.split())

        if not query_words:
            return 0.0

        intersection = query_words & content_words
        union = query_words | content_words

        # Jaccard similarity
        return len(intersection) / len(union) if union else 0.0

    async def reinforce_knowledge(self, memory_id: UUID, strength_boost: float = 0.2) -> bool:
        """Reinforce a piece of knowledge."""
        memory = self._memories.get(memory_id)
        if not memory:
            return False

        memory.current_strength = min(1.0, memory.current_strength + strength_boost)
        memory.decay_rate = max(0.001, memory.decay_rate * 0.8)

        self.logger.info(
            "knowledge_reinforced",
            memory_id=memory_id,
            new_strength=memory.current_strength,
        )

        return True

    async def get_weakest_memories(
        self,
        agent_id: UUID,
        limit: int = 10,
    ) -> List[MemoryEntry]:
        """Get weakest memories (candidates for cleanup)."""
        agent_memories = [
            mem for mem in self._memories.values() if mem.agent_id == agent_id
        ]

        # Sort by strength (weakest first)
        agent_memories.sort(key=lambda x: x.current_strength)

        return agent_memories[:limit]

    async def cleanup_weak_memories(
        self,
        agent_id: UUID,
        threshold: float = 0.1,
    ) -> int:
        """Remove memories below strength threshold."""
        to_delete = [
            mid
            for mid, mem in self._memories.items()
            if mem.agent_id == agent_id and mem.current_strength < threshold
        ]

        for memory_id in to_delete:
            await self.delete(memory_id)

        self.logger.info("weak_memories_cleaned", count=len(to_delete), agent_id=agent_id)
        return len(to_delete)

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
