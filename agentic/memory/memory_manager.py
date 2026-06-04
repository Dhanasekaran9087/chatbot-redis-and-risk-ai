"""
Unified memory manager integrating all memory types.

Provides:
- Single interface for all memory operations
- Automatic routing to appropriate memory type
- Memory consolidation and cleanup
- Cross-memory search
"""

import asyncio
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from uuid import UUID

from agentic.memory.base_memory import (
    MemoryEntry,
    MemoryImportance,
    MemoryQuery,
    MemorySearchResult,
    MemoryType,
)
from agentic.memory.episodic_memory import EpisodicMemory
from agentic.memory.semantic_memory import SemanticMemory
from agentic.memory.shared_memory import SharedMemory
from agentic.memory.working_memory import WorkingMemory
from agentic.observability.logger import AgenticLogger
from agentic.observability.metrics import get_metrics


class MemoryManager:
    """
    Unified memory manager for all memory types.

    Features:
    - Automatic routing to appropriate memory type
    - Cross-memory search
    - Periodic consolidation
    - Memory statistics and monitoring
    """

    def __init__(
        self,
        working_memory_size: int = 10,
        enable_consolidation: bool = True,
        consolidation_interval_hours: int = 24,
    ):
        self.logger = AgenticLogger(__name__)
        self.metrics = get_metrics()

        # Memory stores
        self.episodic = EpisodicMemory()
        self.semantic = SemanticMemory()
        self.working = WorkingMemory(
            capacity=working_memory_size,
            overflow_handler=self.episodic,
        )
        self.shared = SharedMemory()

        # Backward compatibility aliases
        self._episodic_memory = self.episodic
        self._semantic_memory = self.semantic
        self._working_memory = self.working
        self._shared_memory = self.shared

        # Consolidation
        self.enable_consolidation = enable_consolidation
        self.consolidation_interval = consolidation_interval_hours
        self._consolidation_task: Optional[asyncio.Task] = None

    async def initialize(self) -> None:
        """Initialize all memory stores."""
        await self.episodic.initialize()
        await self.semantic.initialize()
        await self.working.initialize()
        await self.shared.initialize()

        # Start consolidation task
        if self.enable_consolidation:
            self._consolidation_task = asyncio.create_task(
                self._consolidation_loop()
            )

        self.logger.info("memory_manager_initialized")

    async def shutdown(self) -> None:
        """Shutdown memory manager."""
        if self._consolidation_task:
            self._consolidation_task.cancel()
            try:
                await self._consolidation_task
            except asyncio.CancelledError:
                pass

        self.logger.info("memory_manager_shutdown")

    async def store(
        self,
        content: str,
        agent_id: UUID,
        memory_type: MemoryType,
        importance: MemoryImportance = MemoryImportance.MEDIUM,
        metadata: Optional[Dict[str, Any]] = None,
        tags: Optional[List[str]] = None,
        embedding: Optional[List[float]] = None,
    ) -> str:
        """
        Store a memory in the appropriate memory store.

        Args:
            content: Memory content
            agent_id: Agent ID
            memory_type: Type of memory
            importance: Importance level
            metadata: Additional metadata
            tags: Tags for categorization
            embedding: Vector embedding

        Returns:
            Memory ID
        """
        # Create memory entry
        entry = MemoryEntry(
            agent_id=agent_id,
            memory_type=memory_type,
            content=content,
            importance=importance,
            metadata=metadata or {},
            tags=tags or [],
            embedding=embedding,
        )

        # Route to appropriate store
        if memory_type == MemoryType.EPISODIC:
            memory_id = await self.episodic.store(entry)
        elif memory_type == MemoryType.SEMANTIC:
            memory_id = await self.semantic.store(entry)
        elif memory_type == MemoryType.WORKING:
            memory_id = await self.working.store(entry)
        elif memory_type == MemoryType.SHARED:
            memory_id = await self.shared.store(entry)
        else:
            raise ValueError(f"Unknown memory type: {memory_type}")

        # Record metrics
        self.metrics.record_memory_operation(
            operation_type="store",
            memory_type=memory_type.value,
        )

        self.logger.info(
            "memory_stored",
            memory_id=memory_id,
            memory_type=memory_type.value,
            agent_id=agent_id,
        )

        return memory_id

    async def retrieve(
        self,
        memory_id: UUID,
        memory_type: Optional[MemoryType] = None,
    ) -> Optional[MemoryEntry]:
        """
        Retrieve a memory by ID.

        Args:
            memory_id: Memory ID
            memory_type: Optional memory type hint

        Returns:
            Memory entry if found
        """
        # Try all stores if type not specified
        if memory_type:
            stores = [self._get_store(memory_type)]
        else:
            stores = [self.episodic, self.semantic, self.working, self.shared]

        for store in stores:
            memory = await store.retrieve(memory_id)
            if memory:
                self.metrics.record_memory_operation(
                    operation_type="retrieve",
                    memory_type=memory.memory_type.value,
                )
                return memory

        return None

    async def search(
        self,
        query_text: str,
        agent_id: Optional[UUID] = None,
        memory_types: Optional[List[MemoryType]] = None,
        min_importance: Optional[MemoryImportance] = None,
        min_relevance: float = 0.0,
        max_results: int = 10,
        tags: Optional[List[str]] = None,
    ) -> List[MemorySearchResult]:
        """
        Search across all memory types.

        Args:
            query_text: Search query
            agent_id: Filter by agent ID
            memory_types: Filter by memory types
            min_importance: Minimum importance level
            min_relevance: Minimum relevance score
            max_results: Maximum number of results
            tags: Filter by tags

        Returns:
            List of search results
        """
        query = MemoryQuery(
            query_text=query_text,
            agent_id=agent_id,
            memory_types=memory_types or [],
            min_importance=min_importance,
            min_relevance=min_relevance,
            max_results=max_results * 2,  # Get more for cross-store ranking
            tags=tags or [],
        )

        # Search all stores in parallel
        search_tasks = []

        if not memory_types or MemoryType.EPISODIC in memory_types:
            search_tasks.append(self.episodic.search(query))

        if not memory_types or MemoryType.SEMANTIC in memory_types:
            search_tasks.append(self.semantic.search(query))

        if not memory_types or MemoryType.WORKING in memory_types:
            search_tasks.append(self.working.search(query))

        if not memory_types or MemoryType.SHARED in memory_types:
            search_tasks.append(self.shared.search(query))

        results_list = await asyncio.gather(*search_tasks)

        # Merge and re-rank results
        all_results = []
        for results in results_list:
            all_results.extend(results)

        # Sort by relevance score
        all_results.sort(key=lambda x: x.relevance_score, reverse=True)

        # Re-assign ranks
        for i, result in enumerate(all_results):
            result.rank = i + 1

        # Limit results
        final_results = all_results[:max_results]

        self.metrics.record_memory_operation(
            operation_type="search",
            memory_type="all",
        )

        return final_results

    async def delete(
        self,
        memory_id: UUID,
        memory_type: Optional[MemoryType] = None,
    ) -> bool:
        """Delete a memory."""
        if memory_type:
            store = self._get_store(memory_type)
            return await store.delete(memory_id)

        # Try all stores
        for store in [self.episodic, self.semantic, self.working, self.shared]:
            if await store.delete(memory_id):
                return True

        return False

    async def consolidate_memories(self, agent_id: UUID) -> Dict[str, int]:
        """
        Consolidate memories for an agent.

        Performs:
        - Move important working memory to episodic
        - Merge similar semantic memories
        - Cleanup weak memories
        - Reinforce frequently accessed memories

        Args:
            agent_id: Agent ID

        Returns:
            Dict with consolidation statistics
        """
        stats = {}

        # Consolidate working memory
        stats["working_consolidated"] = await self.working.consolidate(agent_id)

        # Consolidate episodic memory
        stats["episodic_consolidated"] = await self.episodic.consolidate(agent_id)

        # Consolidate semantic memory
        stats["semantic_consolidated"] = await self.semantic.consolidate(agent_id)

        # Cleanup weak semantic memories
        stats["weak_cleaned"] = await self.semantic.cleanup_weak_memories(
            agent_id, threshold=0.1
        )

        self.logger.info(
            "memories_consolidated",
            agent_id=agent_id,
            stats=stats,
        )

        return stats

    async def get_context(
        self,
        agent_id: UUID,
        query: str,
        max_context_items: int = 5,
    ) -> List[MemoryEntry]:
        """
        Get relevant context for a query.

        Combines working memory with relevant episodic/semantic memories.

        Args:
            agent_id: Agent ID
            query: Query text
            max_context_items: Maximum context items

        Returns:
            List of relevant memories
        """
        # Get working memory (most recent context)
        working_memories = self.working.get_buffer_contents()
        agent_working = [m for m in working_memories if m.agent_id == agent_id]

        # Search for relevant episodic/semantic memories
        search_results = await self.search(
            query_text=query,
            agent_id=agent_id,
            memory_types=[MemoryType.EPISODIC, MemoryType.SEMANTIC],
            max_results=max_context_items,
        )

        # Combine working memory with search results
        context = agent_working[:max_context_items]

        # Add relevant memories that aren't already in working memory
        working_ids = {m.memory_id for m in context}
        for result in search_results:
            if result.memory.memory_id not in working_ids:
                context.append(result.memory)
                if len(context) >= max_context_items:
                    break

        return context[:max_context_items]

    async def get_statistics(self, agent_id: Optional[UUID] = None) -> Dict[str, Any]:
        """Get memory statistics."""
        episodic_stats = await self._get_store_stats(self.episodic, agent_id)
        semantic_stats = await self._get_store_stats(self.semantic, agent_id)
        working_stats = await self._get_store_stats(self.working, agent_id)
        shared_stats = await self._get_store_stats(self.shared, agent_id)

        stats = {
            "episodic": episodic_stats,
            "semantic": semantic_stats,
            "working": working_stats,
            "shared": shared_stats,
            # Add top-level convenience keys for tests
            "total_memories": (
                episodic_stats["total_count"]
                + semantic_stats["total_count"]
                + working_stats["total_count"]
                + shared_stats["total_count"]
            ),
            "episodic_count": episodic_stats["total_count"],
            "semantic_count": semantic_stats["total_count"],
            "working_count": working_stats["total_count"],
            "shared_count": shared_stats["total_count"],
        }

        if hasattr(self.working, "get_capacity_info"):
            stats["working_capacity"] = self.working.get_capacity_info()

        return stats

    def _get_store(self, memory_type: MemoryType):
        """Get memory store by type."""
        if memory_type == MemoryType.EPISODIC:
            return self.episodic
        elif memory_type == MemoryType.SEMANTIC:
            return self.semantic
        elif memory_type == MemoryType.WORKING:
            return self.working
        elif memory_type == MemoryType.SHARED:
            return self.shared
        else:
            raise ValueError(f"Unknown memory type: {memory_type}")

    async def _get_store_stats(self, store, agent_id: Optional[UUID]) -> Dict[str, Any]:
        """Get statistics for a memory store."""
        # Use public get_all method instead of private _memories attribute
        memories = await store.get_all(agent_id)

        return {
            "total_count": len(memories),
            "by_importance": self._count_by_importance(memories),
        }

    def _count_by_importance(self, memories: List[MemoryEntry]) -> Dict[str, int]:
        """Count memories by importance."""
        counts = {
            "low": 0,
            "medium": 0,
            "high": 0,
            "critical": 0,
        }

        for memory in memories:
            counts[memory.importance.value] += 1

        return counts

    async def _consolidation_loop(self) -> None:
        """Background task for periodic memory consolidation."""
        while True:
            try:
                await asyncio.sleep(self.consolidation_interval * 3600)

                # Get all unique agent IDs using public get_all method
                agent_ids = set()
                for store in [self.episodic, self.semantic, self.working, self.shared]:
                    memories = await store.get_all()
                    for memory in memories:
                        agent_ids.add(memory.agent_id)

                # Consolidate for each agent
                for agent_id in agent_ids:
                    await self.consolidate_memories(agent_id)

                self.logger.info(
                    "periodic_consolidation_completed",
                    agents_processed=len(agent_ids),
                )

            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.logger.error(
                    "consolidation_loop_error",
                    error=str(e),
                )
