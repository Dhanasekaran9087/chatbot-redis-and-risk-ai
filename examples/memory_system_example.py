"""
Example demonstrating the complete memory system.

Shows:
- Episodic memory (conversation history)
- Semantic memory (long-term knowledge)
- Working memory (context window)
- Shared memory (cross-agent knowledge)
- Memory consolidation
- Cross-memory search
"""

import asyncio
from uuid import uuid4

from agentic.memory.base_memory import MemoryImportance, MemoryType
from agentic.memory.memory_manager import MemoryManager
from agentic.observability.logger import AgenticLogger


async def example_episodic_memory():
    """Example of episodic memory for conversation history."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="episodic_memory")

    # Create memory manager
    memory_mgr = MemoryManager()
    await memory_mgr.initialize()

    agent_id = uuid4()

    # Store conversation history
    messages = [
        "User: What's the weather like today?",
        "Agent: It's sunny and warm, about 75°F.",
        "User: Should I bring an umbrella?",
        "Agent: No, you won't need an umbrella today.",
        "User: Thanks for the info!",
        "Agent: You're welcome! Have a great day!",
    ]

    memory_ids = []
    for i, message in enumerate(messages):
        importance = (
            MemoryImportance.HIGH if "weather" in message.lower()
            else MemoryImportance.MEDIUM
        )

        memory_id = await memory_mgr.store(
            content=message,
            agent_id=agent_id,
            memory_type=MemoryType.EPISODIC,
            importance=importance,
            tags=["conversation", "weather"],
        )
        memory_ids.append(memory_id)

    logger.info("episodic_memories_stored", count=len(memory_ids))

    # Search conversation history
    results = await memory_mgr.search(
        query_text="weather umbrella",
        agent_id=agent_id,
        memory_types=[MemoryType.EPISODIC],
        max_results=3,
    )

    logger.info("search_results", count=len(results))
    for result in results:
        logger.info(
            "search_result",
            rank=result.rank,
            relevance=result.relevance_score,
            content=result.memory.content[:50],
        )

    # Get recent memories
    recent = await memory_mgr.episodic.get_recent_memories(
        agent_id=agent_id,
        limit=3,
        time_window_hours=24,
    )

    logger.info("recent_memories", count=len(recent))

    await memory_mgr.shutdown()


async def example_semantic_memory():
    """Example of semantic memory for long-term knowledge."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="semantic_memory")

    memory_mgr = MemoryManager()
    await memory_mgr.initialize()

    agent_id = uuid4()

    # Store facts and concepts
    facts = [
        "Python is a high-level programming language.",
        "Machine learning is a subset of artificial intelligence.",
        "Neural networks are inspired by biological neurons.",
        "Deep learning uses multiple layers of neural networks.",
        "NLP stands for Natural Language Processing.",
    ]

    for fact in facts:
        await memory_mgr.store(
            content=fact,
            agent_id=agent_id,
            memory_type=MemoryType.SEMANTIC,
            importance=MemoryImportance.HIGH,
            tags=["fact", "ai", "programming"],
        )

    logger.info("semantic_memories_stored", count=len(facts))

    # Search for knowledge
    results = await memory_mgr.search(
        query_text="machine learning neural networks",
        agent_id=agent_id,
        memory_types=[MemoryType.SEMANTIC],
        max_results=3,
    )

    logger.info("knowledge_search_results", count=len(results))
    for result in results:
        logger.info(
            "knowledge_result",
            rank=result.rank,
            relevance=result.relevance_score,
            content=result.memory.content,
        )

    # Reinforce knowledge
    if results:
        memory_id = results[0].memory.memory_id
        await memory_mgr.semantic.reinforce_knowledge(memory_id, strength_boost=0.3)
        logger.info("knowledge_reinforced", memory_id=memory_id)

    await memory_mgr.shutdown()


async def example_working_memory():
    """Example of working memory for context management."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="working_memory")

    # Create memory manager with small working memory
    memory_mgr = MemoryManager(working_memory_size=5)
    await memory_mgr.initialize()

    agent_id = uuid4()

    # Add items to working memory (simulating conversation context)
    context_items = [
        "Discussing project requirements",
        "User mentioned deadline is Friday",
        "Need to include authentication",
        "Database should be PostgreSQL",
        "API should use REST",
        "Frontend should be React",  # This will cause eviction
        "Backend should be Python",  # This will cause eviction
    ]

    for item in context_items:
        await memory_mgr.store(
            content=item,
            agent_id=agent_id,
            memory_type=MemoryType.WORKING,
            importance=MemoryImportance.MEDIUM,
        )

    # Check capacity
    capacity_info = memory_mgr.working.get_capacity_info()
    logger.info("working_memory_capacity", info=capacity_info)

    # Get current context
    buffer_contents = memory_mgr.working.get_buffer_contents()
    logger.info("current_context", items=len(buffer_contents))

    for memory in buffer_contents:
        logger.info("context_item", content=memory.content)

    await memory_mgr.shutdown()


async def example_shared_memory():
    """Example of shared memory for cross-agent knowledge."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="shared_memory")

    memory_mgr = MemoryManager()
    await memory_mgr.initialize()

    # Multiple agents
    agent1_id = uuid4()
    agent2_id = uuid4()
    agent3_id = uuid4()

    # Agent 1 contributes knowledge
    memory_id = await memory_mgr.store(
        content="The API endpoint for user authentication is /api/v1/auth/login",
        agent_id=agent1_id,
        memory_type=MemoryType.SHARED,
        importance=MemoryImportance.HIGH,
        tags=["api", "authentication", "endpoint"],
    )

    logger.info("shared_knowledge_contributed", agent_id=agent1_id, memory_id=memory_id)

    # Grant access to Agent 2
    await memory_mgr.shared.grant_access(UUID(memory_id), agent2_id)
    logger.info("access_granted", agent_id=agent2_id)

    # Agent 2 searches for shared knowledge
    results = await memory_mgr.search(
        query_text="authentication endpoint",
        agent_id=agent2_id,
        memory_types=[MemoryType.SHARED],
    )

    logger.info("shared_knowledge_found", count=len(results), agent_id=agent2_id)

    # Agent 3 tries to access (should fail - no access)
    results_agent3 = await memory_mgr.search(
        query_text="authentication endpoint",
        agent_id=agent3_id,
        memory_types=[MemoryType.SHARED],
    )

    logger.info(
        "shared_knowledge_access_denied",
        count=len(results_agent3),
        agent_id=agent3_id,
    )

    # Make knowledge public
    await memory_mgr.shared.make_public(UUID(memory_id))
    logger.info("knowledge_made_public", memory_id=memory_id)

    # Now Agent 3 can access
    results_agent3_public = await memory_mgr.search(
        query_text="authentication endpoint",
        agent_id=agent3_id,
        memory_types=[MemoryType.SHARED],
    )

    logger.info(
        "public_knowledge_accessed",
        count=len(results_agent3_public),
        agent_id=agent3_id,
    )

    await memory_mgr.shutdown()


async def example_memory_consolidation():
    """Example of memory consolidation."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="memory_consolidation")

    memory_mgr = MemoryManager(working_memory_size=3)
    await memory_mgr.initialize()

    agent_id = uuid4()

    # Add many items to working memory
    for i in range(10):
        importance = (
            MemoryImportance.HIGH if i % 3 == 0
            else MemoryImportance.MEDIUM
        )

        await memory_mgr.store(
            content=f"Task item {i}: Important work item",
            agent_id=agent_id,
            memory_type=MemoryType.WORKING,
            importance=importance,
        )

    # Add episodic memories
    for i in range(5):
        await memory_mgr.store(
            content=f"Conversation {i}: Discussion about project",
            agent_id=agent_id,
            memory_type=MemoryType.EPISODIC,
            importance=MemoryImportance.MEDIUM,
            tags=["conversation"],
        )

    # Get stats before consolidation
    stats_before = memory_mgr.get_statistics(agent_id)
    logger.info("stats_before_consolidation", stats=stats_before)

    # Consolidate memories
    consolidation_results = await memory_mgr.consolidate_memories(agent_id)
    logger.info("consolidation_results", results=consolidation_results)

    # Get stats after consolidation
    stats_after = memory_mgr.get_statistics(agent_id)
    logger.info("stats_after_consolidation", stats=stats_after)

    await memory_mgr.shutdown()


async def example_context_retrieval():
    """Example of context-aware retrieval."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="context_retrieval")

    memory_mgr = MemoryManager()
    await memory_mgr.initialize()

    agent_id = uuid4()

    # Populate different memory types
    # Working memory (current context)
    await memory_mgr.store(
        content="Currently working on user authentication feature",
        agent_id=agent_id,
        memory_type=MemoryType.WORKING,
        importance=MemoryImportance.HIGH,
    )

    # Episodic memory (past conversations)
    await memory_mgr.store(
        content="Yesterday discussed security requirements for authentication",
        agent_id=agent_id,
        memory_type=MemoryType.EPISODIC,
        importance=MemoryImportance.MEDIUM,
        tags=["authentication", "security"],
    )

    # Semantic memory (knowledge)
    await memory_mgr.store(
        content="JWT tokens are commonly used for stateless authentication",
        agent_id=agent_id,
        memory_type=MemoryType.SEMANTIC,
        importance=MemoryImportance.HIGH,
        tags=["authentication", "jwt", "security"],
    )

    # Get relevant context for a query
    context = await memory_mgr.get_context(
        agent_id=agent_id,
        query="How should I implement authentication?",
        max_context_items=5,
    )

    logger.info("context_retrieved", items=len(context))

    for i, memory in enumerate(context):
        logger.info(
            "context_item",
            rank=i + 1,
            type=memory.memory_type.value,
            content=memory.content,
        )

    await memory_mgr.shutdown()


async def example_cross_memory_search():
    """Example of searching across all memory types."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="cross_memory_search")

    memory_mgr = MemoryManager()
    await memory_mgr.initialize()

    agent_id = uuid4()

    # Populate all memory types with related information
    await memory_mgr.store(
        content="Python is great for data science",
        agent_id=agent_id,
        memory_type=MemoryType.SEMANTIC,
        tags=["python", "data science"],
    )

    await memory_mgr.store(
        content="User asked about Python libraries for data analysis",
        agent_id=agent_id,
        memory_type=MemoryType.EPISODIC,
        tags=["python", "question"],
    )

    await memory_mgr.store(
        content="Currently helping with Python data analysis task",
        agent_id=agent_id,
        memory_type=MemoryType.WORKING,
        tags=["python", "current"],
    )

    # Search across all memory types
    results = await memory_mgr.search(
        query_text="Python data",
        agent_id=agent_id,
        # memory_types not specified = search all
        max_results=10,
    )

    logger.info("cross_memory_search_results", count=len(results))

    for result in results:
        logger.info(
            "result",
            rank=result.rank,
            type=result.memory.memory_type.value,
            relevance=result.relevance_score,
            content=result.memory.content,
        )

    await memory_mgr.shutdown()


async def main():
    """Run all memory examples."""
    await example_episodic_memory()
    print("\n" + "=" * 60 + "\n")

    await example_semantic_memory()
    print("\n" + "=" * 60 + "\n")

    await example_working_memory()
    print("\n" + "=" * 60 + "\n")

    await example_shared_memory()
    print("\n" + "=" * 60 + "\n")

    await example_memory_consolidation()
    print("\n" + "=" * 60 + "\n")

    await example_context_retrieval()
    print("\n" + "=" * 60 + "\n")

    await example_cross_memory_search()


if __name__ == "__main__":
    asyncio.run(main())
