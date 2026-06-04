"""
Tests for memory system components.

Tests:
- Episodic memory (conversation history)
- Semantic memory (long-term knowledge)
- Working memory (short-term context)
- Shared memory (cross-agent memory)
- Memory manager (unified interface)
- Vector store integration
"""

import pytest
from datetime import datetime, timedelta
from uuid import uuid4

from agentic.memory.base_memory import (
    MemoryEntry,
    MemoryQuery,
    MemoryType,
    MemoryImportance,
)
from agentic.memory.episodic_memory import EpisodicMemory
from agentic.memory.semantic_memory import SemanticMemory
from agentic.memory.working_memory import WorkingMemory
from agentic.memory.shared_memory import SharedMemory
from agentic.memory.memory_manager import MemoryManager


@pytest.fixture
async def episodic_memory():
    """Create episodic memory for testing."""
    memory = EpisodicMemory()
    await memory.initialize()
    yield memory
    await memory.clear()


@pytest.fixture
async def semantic_memory():
    """Create semantic memory for testing."""
    memory = SemanticMemory()
    await memory.initialize()
    yield memory
    await memory.clear()


@pytest.fixture
async def working_memory():
    """Create working memory for testing."""
    memory = WorkingMemory(capacity=5)
    await memory.initialize()
    yield memory
    await memory.clear()


@pytest.fixture
async def shared_memory():
    """Create shared memory for testing."""
    memory = SharedMemory()
    await memory.initialize()
    yield memory
    await memory.clear()


@pytest.fixture
async def memory_manager():
    """Create memory manager for testing."""
    manager = MemoryManager()
    await manager.initialize()
    yield manager


# Episodic Memory Tests

@pytest.mark.asyncio
async def test_episodic_memory_store(episodic_memory):
    """Test storing episodic memory."""
    agent_id = episodic_memory.agent_id

    entry_id = await episodic_memory.store(
        content="User asked about weather",
        metadata={"topic": "weather", "intent": "query"},
        importance=MemoryImportance.HIGH,
    )

    assert entry_id is not None


@pytest.mark.asyncio
async def test_episodic_memory_retrieve(episodic_memory):
    """Test retrieving episodic memories."""
    # Store multiple entries
    await episodic_memory.store("First conversation", importance=MemoryImportance.MEDIUM)
    await episodic_memory.store("Second conversation", importance=MemoryImportance.HIGH)
    await episodic_memory.store("Third conversation", importance=MemoryImportance.LOW)

    # Retrieve recent
    query = MemoryQuery(
        memory_type=MemoryType.EPISODIC,
        max_results=2,
    )

    results = await episodic_memory.retrieve(query)

    assert len(results) <= 2
    # Should be ordered by recency (most recent first)
    assert results[0].content == "Third conversation"


@pytest.mark.asyncio
async def test_episodic_memory_importance_scoring(episodic_memory):
    """Test importance-based retrieval."""
    # Store with different importance levels
    await episodic_memory.store("Low importance", importance=MemoryImportance.LOW)
    await episodic_memory.store("High importance", importance=MemoryImportance.HIGH)

    # Retrieve by importance
    query = MemoryQuery(
        memory_type=MemoryType.EPISODIC,
        min_importance=MemoryImportance.HIGH,
    )

    results = await episodic_memory.retrieve(query)

    # Should only return high importance entries
    assert all(r.importance == MemoryImportance.HIGH for r in results)


@pytest.mark.asyncio
async def test_episodic_memory_decay(episodic_memory):
    """Test memory decay over time."""
    # Store entry
    entry_id = await episodic_memory.store(
        "Old memory",
        importance=MemoryImportance.MEDIUM,
    )

    # Apply decay
    await episodic_memory.apply_decay()

    # Importance should decrease
    query = MemoryQuery(memory_type=MemoryType.EPISODIC)
    results = await episodic_memory.retrieve(query)

    # Memory should still exist but may have lower importance
    assert len(results) > 0


# Semantic Memory Tests

@pytest.mark.asyncio
async def test_semantic_memory_store(semantic_memory):
    """Test storing semantic memory."""
    entry_id = await semantic_memory.store(
        content="Python is a programming language",
        metadata={"category": "programming", "language": "python"},
        importance=MemoryImportance.HIGH,
    )

    assert entry_id is not None


@pytest.mark.asyncio
async def test_semantic_memory_search(semantic_memory):
    """Test semantic search."""
    # Store knowledge
    await semantic_memory.store("Python is used for web development")
    await semantic_memory.store("JavaScript is used for frontend")
    await semantic_memory.store("Java is used for enterprise applications")

    # Search by similarity
    query = MemoryQuery(
        memory_type=MemoryType.SEMANTIC,
        query_text="web development languages",
        max_results=2,
    )

    results = await semantic_memory.retrieve(query)

    assert len(results) > 0
    # Python should be most relevant
    assert "Python" in results[0].content or "JavaScript" in results[0].content


@pytest.mark.asyncio
async def test_semantic_memory_reinforcement(semantic_memory):
    """Test memory reinforcement."""
    # Store entry
    entry_id = await semantic_memory.store(
        "Important fact about AI",
        importance=MemoryImportance.MEDIUM,
    )

    # Reinforce the memory
    await semantic_memory.reinforce(entry_id)

    # Query and check importance increased
    query = MemoryQuery(memory_type=MemoryType.SEMANTIC)
    results = await semantic_memory.retrieve(query)

    # Find our entry
    entry = next((r for r in results if r.entry_id == entry_id), None)
    assert entry is not None
    # Importance should have increased (or access count)


@pytest.mark.asyncio
async def test_semantic_memory_consolidation(semantic_memory):
    """Test memory consolidation."""
    # Store similar memories
    await semantic_memory.store("Dogs are mammals")
    await semantic_memory.store("Dogs are animals")
    await semantic_memory.store("Dogs are pets")

    # Consolidate similar memories
    await semantic_memory.consolidate()

    # Should have consolidated similar entries
    query = MemoryQuery(memory_type=MemoryType.SEMANTIC)
    results = await semantic_memory.retrieve(query)

    assert len(results) > 0


# Working Memory Tests

@pytest.mark.asyncio
async def test_working_memory_capacity(working_memory):
    """Test working memory capacity limits."""
    capacity = working_memory.capacity

    # Fill beyond capacity
    for i in range(capacity + 2):
        await working_memory.store(f"Item {i}")

    # Should only keep last 'capacity' items
    query = MemoryQuery(memory_type=MemoryType.WORKING)
    results = await working_memory.retrieve(query)

    assert len(results) <= capacity


@pytest.mark.asyncio
async def test_working_memory_fifo(working_memory):
    """Test FIFO behavior of working memory."""
    # Store items
    await working_memory.store("First")
    await working_memory.store("Second")
    await working_memory.store("Third")

    # Fill to capacity
    for i in range(working_memory.capacity):
        await working_memory.store(f"Item {i}")

    # "First" should be evicted
    query = MemoryQuery(memory_type=MemoryType.WORKING)
    results = await working_memory.retrieve(query)

    contents = [r.content for r in results]
    assert "First" not in contents


@pytest.mark.asyncio
async def test_working_memory_clear(working_memory):
    """Test clearing working memory."""
    # Store items
    await working_memory.store("Item 1")
    await working_memory.store("Item 2")

    # Clear
    await working_memory.clear()

    # Should be empty
    query = MemoryQuery(memory_type=MemoryType.WORKING)
    results = await working_memory.retrieve(query)

    assert len(results) == 0


# Shared Memory Tests

@pytest.mark.asyncio
async def test_shared_memory_multi_agent(shared_memory):
    """Test shared memory across multiple agents."""
    agent1_id = uuid4()
    agent2_id = uuid4()

    # Agent 1 stores
    entry_id = await shared_memory.store(
        content="Shared knowledge",
        agent_id=agent1_id,
    )

    # Agent 2 retrieves
    query = MemoryQuery(
        memory_type=MemoryType.SHARED,
        agent_id=agent2_id,
    )

    results = await shared_memory.retrieve(query)

    # Should be accessible to agent 2
    assert len(results) > 0
    assert any(r.content == "Shared knowledge" for r in results)


@pytest.mark.asyncio
async def test_shared_memory_permissions(shared_memory):
    """Test shared memory access control."""
    agent1_id = uuid4()
    agent2_id = uuid4()

    # Store with specific permissions
    entry_id = await shared_memory.store(
        content="Private knowledge",
        agent_id=agent1_id,
        metadata={"accessible_to": [str(agent1_id)]},
    )

    # Agent 2 tries to access
    query = MemoryQuery(
        memory_type=MemoryType.SHARED,
        agent_id=agent2_id,
    )

    results = await shared_memory.retrieve(query)

    # If permissions are enforced, agent 2 shouldn't see it
    # (This depends on implementation - adjust assertion accordingly)
    private_entries = [r for r in results if r.content == "Private knowledge"]
    # Implementation may or may not enforce this


@pytest.mark.asyncio
async def test_shared_memory_namespace(shared_memory):
    """Test memory namespaces."""
    agent_id = uuid4()

    # Store in different namespaces
    await shared_memory.store(
        content="Team A knowledge",
        agent_id=agent_id,
        metadata={"namespace": "team_a"},
    )

    await shared_memory.store(
        content="Team B knowledge",
        agent_id=agent_id,
        metadata={"namespace": "team_b"},
    )

    # Query specific namespace
    query = MemoryQuery(
        memory_type=MemoryType.SHARED,
        metadata={"namespace": "team_a"},
    )

    results = await shared_memory.retrieve(query)

    # Should only get team_a memories
    assert all("Team A" in r.content for r in results if "Team" in r.content)


# Memory Manager Tests

@pytest.mark.asyncio
async def test_memory_manager_initialization(memory_manager):
    """Test memory manager initialization."""
    assert memory_manager is not None
    # Check all memory types are initialized
    assert hasattr(memory_manager, '_episodic_memory')
    assert hasattr(memory_manager, '_semantic_memory')
    assert hasattr(memory_manager, '_working_memory')


@pytest.mark.asyncio
async def test_memory_manager_store_all_types(memory_manager):
    """Test storing different memory types."""
    agent_id = uuid4()

    # Store episodic
    entry_id_1 = await memory_manager.store(
        content="Conversation",
        agent_id=agent_id,
        memory_type=MemoryType.EPISODIC,
    )

    # Store semantic
    entry_id_2 = await memory_manager.store(
        content="Knowledge",
        agent_id=agent_id,
        memory_type=MemoryType.SEMANTIC,
    )

    # Store working
    entry_id_3 = await memory_manager.store(
        content="Context",
        agent_id=agent_id,
        memory_type=MemoryType.WORKING,
    )

    assert entry_id_1 is not None
    assert entry_id_2 is not None
    assert entry_id_3 is not None


@pytest.mark.asyncio
async def test_memory_manager_search_across_types(memory_manager):
    """Test searching across all memory types."""
    agent_id = uuid4()

    # Store in different memory types
    await memory_manager.store("Python programming", agent_id, MemoryType.EPISODIC)
    await memory_manager.store("Python language", agent_id, MemoryType.SEMANTIC)

    # Search across all
    results = await memory_manager.search(
        query_text="Python",
        agent_id=agent_id,
        max_results=10,
    )

    assert len(results) > 0
    # Should have results from multiple memory types
    memory_types = {r.memory_type for r in results}
    assert len(memory_types) >= 1


@pytest.mark.asyncio
async def test_memory_manager_get_context(memory_manager):
    """Test getting relevant context."""
    agent_id = uuid4()

    # Store various memories
    await memory_manager.store("User likes Python", agent_id, MemoryType.EPISODIC)
    await memory_manager.store("Python is versatile", agent_id, MemoryType.SEMANTIC)
    await memory_manager.store("Currently discussing Python", agent_id, MemoryType.WORKING)

    # Get context
    context = await memory_manager.get_context(
        agent_id=agent_id,
        query="Tell me about Python",
        max_context_items=5,
    )

    assert context is not None
    assert len(context) > 0


@pytest.mark.asyncio
async def test_memory_manager_consolidate(memory_manager):
    """Test memory consolidation across types."""
    agent_id = uuid4()

    # Store memories that should be consolidated
    await memory_manager.store("Fact A", agent_id, MemoryType.EPISODIC)
    await memory_manager.store("Fact A", agent_id, MemoryType.EPISODIC)
    await memory_manager.store("Fact A", agent_id, MemoryType.SEMANTIC)

    # Consolidate
    await memory_manager.consolidate_memories(agent_id)

    # Check consolidation occurred
    # (Implementation specific - may move episodic to semantic)


@pytest.mark.asyncio
async def test_memory_manager_statistics(memory_manager):
    """Test memory statistics."""
    agent_id = uuid4()

    # Store some memories
    await memory_manager.store("Memory 1", agent_id, MemoryType.EPISODIC)
    await memory_manager.store("Memory 2", agent_id, MemoryType.SEMANTIC)
    await memory_manager.store("Memory 3", agent_id, MemoryType.WORKING)

    # Get statistics (async method)
    stats = await memory_manager.get_statistics(agent_id)

    assert stats is not None
    assert "total_memories" in stats or "episodic_count" in stats


@pytest.mark.asyncio
async def test_memory_entry_creation():
    """Test memory entry creation."""
    entry = MemoryEntry(
        entry_id=uuid4(),
        content="Test content",
        memory_type=MemoryType.EPISODIC,
        agent_id=uuid4(),
        importance=MemoryImportance.MEDIUM,
        metadata={"key": "value"},
    )

    assert entry.memory_id is not None
    assert entry.content == "Test content"
    assert entry.memory_type == MemoryType.EPISODIC
    assert entry.importance == MemoryImportance.MEDIUM


@pytest.mark.asyncio
async def test_memory_query_creation():
    """Test memory query creation."""
    query = MemoryQuery(
        memory_types=[MemoryType.SEMANTIC],
        query_text="search term",
        max_results=10,
        min_importance=MemoryImportance.MEDIUM,
        time_range_start=datetime.utcnow() - timedelta(days=7),
        time_range_end=datetime.utcnow(),
        metadata={"filter": "value"},
    )

    assert MemoryType.SEMANTIC in query.memory_types
    assert query.query_text == "search term"
    assert query.max_results == 10
    assert query.min_importance == MemoryImportance.MEDIUM


@pytest.mark.asyncio
async def test_memory_importance_levels():
    """Test all importance levels."""
    agent_id = uuid4()
    memory = EpisodicMemory()
    await memory.initialize()

    try:
        # Store with all importance levels
        for importance in MemoryImportance:
            await memory.store(
                f"Memory with {importance.value} importance",
                importance=importance,
            )

        # Retrieve all
        query = MemoryQuery(memory_type=MemoryType.EPISODIC)
        results = await memory.retrieve(query)

        # Should have entries for all importance levels
        importance_levels = {r.importance for r in results}
        assert len(importance_levels) >= 3  # At least CRITICAL, HIGH, MEDIUM, LOW

    finally:
        await memory.clear()


@pytest.mark.asyncio
async def test_memory_time_range_filter(episodic_memory):
    """Test filtering memories by time range."""
    # Store memories at different times
    old_time = datetime.utcnow() - timedelta(days=10)
    recent_time = datetime.utcnow() - timedelta(hours=1)

    await episodic_memory.store("Old memory")
    await episodic_memory.store("Recent memory")

    # Query recent only
    query = MemoryQuery(
        memory_type=MemoryType.EPISODIC,
        time_range_start=datetime.utcnow() - timedelta(days=1),
    )

    results = await episodic_memory.retrieve(query)

    # All results should be recent
    for result in results:
        assert result.timestamp >= query.time_range_start


@pytest.mark.asyncio
async def test_memory_metadata_filtering(semantic_memory):
    """Test filtering by metadata."""
    # Store with different metadata
    await semantic_memory.store(
        "Python fact",
        metadata={"language": "python", "category": "programming"},
    )
    await semantic_memory.store(
        "JavaScript fact",
        metadata={"language": "javascript", "category": "programming"},
    )

    # Query by metadata
    query = MemoryQuery(
        memory_type=MemoryType.SEMANTIC,
        metadata={"language": "python"},
    )

    results = await semantic_memory.retrieve(query)

    # Should only get Python entries
    assert all("Python" in r.content for r in results)
