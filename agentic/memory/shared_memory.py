"""
Shared memory for cross-agent communication and knowledge sharing.

Provides:
- Shared knowledge pool
- Agent-to-agent information transfer
- Collaborative learning
- Access control
- Optional Redis backend for distributed access
"""

from datetime import datetime
from typing import Any, Dict, List, Optional, Set, Union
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


class SharedMemoryEntry(MemoryEntry):
    """Extended memory entry for shared memories."""

    # Who can access this memory
    authorized_agents: Set[UUID] = set()
    public: bool = False  # Available to all agents

    # Contribution tracking
    contributed_by: UUID
    contributions: List[Dict[str, Any]] = []


class SharedMemory(BaseMemory):
    """
    Shared memory for cross-agent knowledge sharing.

    Features:
    - Shared knowledge pool
    - Access control per memory
    - Contribution tracking
    - Synchronization mechanisms
    - Optional Redis backend for distributed access
    """

    def __init__(
        self,
        agent_id: Optional[UUID] = None,
        storage_backend: Optional["StorageBackend"] = None,
    ):
        self.logger = AgenticLogger(__name__)
        self.agent_id = agent_id or uuid4()
        self._storage_backend = storage_backend
        self._memories: Dict[UUID, SharedMemoryEntry] = {}
        self._agent_subscriptions: Dict[UUID, Set[str]] = {}  # agent_id -> topics

    async def initialize(self) -> None:
        """Initialize shared memory."""
        if self._storage_backend:
            await self._storage_backend.initialize()
            # Load existing entries from backend
            await self._sync_from_backend()
        self.logger.info("shared_memory_initialized")

    async def _sync_from_backend(self) -> None:
        """Sync local cache from storage backend."""
        if not self._storage_backend:
            return

        # Lazy import converters
        from agentic.memory.storage.converters import stored_to_memory_entry

        # Load all shared memories from backend
        stored_entries = await self._storage_backend.list_entries(
            memory_type=MemoryType.SHARED.value,
            limit=1000,
        )

        for stored in stored_entries:
            entry = stored_to_memory_entry(stored)
            # Convert to SharedMemoryEntry
            shared_entry = SharedMemoryEntry(
                **entry.model_dump(),
                contributed_by=entry.agent_id,
                authorized_agents={entry.agent_id},
                public=stored.metadata.get("public", True),
            )
            self._memories[shared_entry.memory_id] = shared_entry

    async def _sync_to_backend(self, entry: SharedMemoryEntry) -> None:
        """Sync an entry to the storage backend."""
        if not self._storage_backend:
            return

        # Lazy import converters
        from agentic.memory.storage.converters import memory_entry_to_stored

        # Add shared-specific fields to metadata
        entry_copy = entry.model_copy()
        entry_copy.metadata = {
            **entry.metadata,
            "public": entry.public,
            "contributed_by": str(entry.contributed_by),
            "authorized_agents": [str(a) for a in entry.authorized_agents],
        }
        stored = memory_entry_to_stored(entry_copy)
        await self._storage_backend.store(stored)

    async def store(
        self,
        entry: Optional[Union[MemoryEntry, SharedMemoryEntry, str]] = None,
        content: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        importance: MemoryImportance = MemoryImportance.MEDIUM,
        tags: Optional[List[str]] = None,
        public: bool = True,  # Shared memory is public by default
        agent_id: Optional[UUID] = None,
        **kwargs
    ) -> str:
        """
        Store in shared memory.

        Can be called either with a MemoryEntry object:
            await store(MemoryEntry(...))
        Or with keyword arguments:
            await store(content="...", public=True, agent_id=some_uuid)
        """
        # Determine agent_id to use
        actual_agent_id = agent_id if agent_id is not None else self.agent_id

        # Handle both API styles
        if isinstance(entry, SharedMemoryEntry):
            # Already a SharedMemoryEntry
            shared_entry = entry
        elif isinstance(entry, MemoryEntry):
            # Convert regular MemoryEntry to SharedMemoryEntry
            shared_entry = SharedMemoryEntry(
                **entry.model_dump(),
                contributed_by=entry.agent_id,
                authorized_agents={entry.agent_id},
                public=public,
            )
        elif isinstance(entry, str) or content is not None:
            # Create from string or keyword arguments
            content_str = entry if isinstance(entry, str) else content
            base_entry = MemoryEntry(
                agent_id=actual_agent_id,
                memory_type=MemoryType.SHARED,
                content=content_str,
                metadata=metadata or {},
                importance=importance,
                tags=tags or [],
            )
            shared_entry = SharedMemoryEntry(
                **base_entry.model_dump(),
                contributed_by=actual_agent_id,
                authorized_agents={actual_agent_id},
                public=public,
            )
        else:
            raise ValueError("Must provide either a MemoryEntry object or content parameter")

        shared_entry.memory_type = MemoryType.SHARED

        self._memories[shared_entry.memory_id] = shared_entry

        # Sync to storage backend
        await self._sync_to_backend(shared_entry)

        self.logger.info(
            "shared_memory_stored",
            memory_id=shared_entry.memory_id,
            contributed_by=shared_entry.contributed_by,
            public=shared_entry.public,
        )

        return str(shared_entry.memory_id)

    async def retrieve(self, memory_id: Union[UUID, MemoryQuery]) -> Union[Optional[MemoryEntry], List[MemorySearchResult]]:
        """
        Retrieve a shared memory by ID or search with query.

        Args:
            memory_id: Either a UUID for direct retrieval or a MemoryQuery for search

        Returns:
            Single MemoryEntry if UUID provided, List of MemorySearchResult if query provided
        """
        # Handle MemoryQuery - delegate to search
        if isinstance(memory_id, MemoryQuery):
            return await self.search(memory_id)

        # Handle UUID - direct retrieval
        return self._memories.get(memory_id)

    async def search(self, query: MemoryQuery) -> List[MemorySearchResult]:
        """Search shared memory."""
        results = []

        # Filter by memory type
        if MemoryType.SHARED not in query.memory_types and query.memory_types:
            return results

        for memory in self._memories.values():
            # Access control check
            if not self._can_access(query.agent_id, memory):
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

            # Calculate relevance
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
        """Delete shared memory."""
        if memory_id in self._memories:
            del self._memories[memory_id]

            # Delete from storage backend
            if self._storage_backend:
                await self._storage_backend.delete(str(memory_id))

            self.logger.info("shared_memory_deleted", memory_id=memory_id)
            return True
        return False

    async def update(self, memory_id: UUID, updates: Dict[str, Any]) -> bool:
        """Update shared memory."""
        memory = self._memories.get(memory_id)
        if not memory:
            return False

        for key, value in updates.items():
            if hasattr(memory, key):
                setattr(memory, key, value)

        return True

    async def clear(self, agent_id: Optional[UUID] = None) -> int:
        """Clear shared memory."""
        if agent_id:
            # Clear memories contributed by this agent
            to_delete = [
                mid
                for mid, mem in self._memories.items()
                if mem.contributed_by == agent_id
            ]
        else:
            to_delete = list(self._memories.keys())

        for memory_id in to_delete:
            del self._memories[memory_id]

        # Clear from storage backend
        if self._storage_backend:
            await self._storage_backend.clear(
                agent_id=str(agent_id) if agent_id else None,
                memory_type=MemoryType.SHARED.value,
            )

        return len(to_delete)

    async def consolidate(self, agent_id: UUID) -> int:
        """Consolidate shared memories."""
        # Not much consolidation needed for shared memory
        return 0

    async def grant_access(
        self,
        memory_id: UUID,
        agent_id: UUID,
    ) -> bool:
        """Grant an agent access to a shared memory."""
        memory = self._memories.get(memory_id)
        if not memory:
            return False

        memory.authorized_agents.add(agent_id)

        self.logger.info(
            "shared_memory_access_granted",
            memory_id=memory_id,
            agent_id=agent_id,
        )

        return True

    async def revoke_access(
        self,
        memory_id: UUID,
        agent_id: UUID,
    ) -> bool:
        """Revoke an agent's access to a shared memory."""
        memory = self._memories.get(memory_id)
        if not memory:
            return False

        memory.authorized_agents.discard(agent_id)

        self.logger.info(
            "shared_memory_access_revoked",
            memory_id=memory_id,
            agent_id=agent_id,
        )

        return True

    async def make_public(self, memory_id: UUID) -> bool:
        """Make a memory public (accessible to all agents)."""
        memory = self._memories.get(memory_id)
        if not memory:
            return False

        memory.public = True

        self.logger.info("shared_memory_made_public", memory_id=memory_id)

        return True

    async def contribute(
        self,
        memory_id: UUID,
        agent_id: UUID,
        contribution: Dict[str, Any],
    ) -> bool:
        """Add a contribution to a shared memory."""
        memory = self._memories.get(memory_id)
        if not memory:
            return False

        # Check access
        if not self._can_access(agent_id, memory):
            return False

        # Add contribution
        contribution_record = {
            "agent_id": str(agent_id),
            "timestamp": datetime.utcnow().isoformat(),
            "data": contribution,
        }

        memory.contributions.append(contribution_record)

        self.logger.info(
            "shared_memory_contribution_added",
            memory_id=memory_id,
            agent_id=agent_id,
        )

        return True

    def subscribe(self, agent_id: UUID, topic: str) -> None:
        """Subscribe an agent to a topic."""
        if agent_id not in self._agent_subscriptions:
            self._agent_subscriptions[agent_id] = set()

        self._agent_subscriptions[agent_id].add(topic)

        self.logger.info(
            "agent_subscribed_to_topic",
            agent_id=agent_id,
            topic=topic,
        )

    def unsubscribe(self, agent_id: UUID, topic: str) -> None:
        """Unsubscribe an agent from a topic."""
        if agent_id in self._agent_subscriptions:
            self._agent_subscriptions[agent_id].discard(topic)

            self.logger.info(
                "agent_unsubscribed_from_topic",
                agent_id=agent_id,
                topic=topic,
            )

    async def get_by_topic(
        self,
        agent_id: UUID,
        topic: str,
        limit: int = 10,
    ) -> List[SharedMemoryEntry]:
        """Get shared memories by topic."""
        # Check subscription
        subscribed_topics = self._agent_subscriptions.get(agent_id, set())

        results = []
        for memory in self._memories.values():
            # Check access
            if not self._can_access(agent_id, memory):
                continue

            # Check topic in tags
            if topic in memory.tags:
                results.append(memory)

        # Sort by creation time (newest first)
        results.sort(key=lambda x: x.created_at, reverse=True)

        return results[:limit]

    def _can_access(self, agent_id: Optional[UUID], memory: SharedMemoryEntry) -> bool:
        """Check if an agent can access a memory."""
        if memory.public:
            return True

        if agent_id is None:
            return False

        return agent_id in memory.authorized_agents or agent_id == memory.contributed_by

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

    async def get_agent_contributions(
        self,
        agent_id: UUID,
        limit: int = 10,
    ) -> List[SharedMemoryEntry]:
        """Get memories contributed by an agent."""
        contributions = [
            mem for mem in self._memories.values() if mem.contributed_by == agent_id
        ]

        # Sort by creation time (newest first)
        contributions.sort(key=lambda x: x.created_at, reverse=True)

        return contributions[:limit]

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
