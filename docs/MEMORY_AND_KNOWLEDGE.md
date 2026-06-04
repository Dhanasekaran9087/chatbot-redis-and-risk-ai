# Memory and Knowledge Systems

Comprehensive guide to the memory architecture in the Agentic AI Framework.

---

## Table of Contents

- [Overview](#overview)
- [Memory Types](#memory-types)
- [Memory Entry](#memory-entry)
- [Memory Operations](#memory-operations)
- [Semantic Memory](#semantic-memory)
- [Episodic Memory](#episodic-memory)
- [Working Memory](#working-memory)
- [Shared Memory](#shared-memory)
- [Memory Manager](#memory-manager)
- [Vector Store](#vector-store)
- [Memory Patterns](#memory-patterns)
- [Best Practices](#best-practices)

---

## Overview

The memory system enables agents to store, retrieve, and reason over information. It's inspired by human cognitive memory systems:

| Memory Type | Human Analogy | Use Case |
|-------------|---------------|----------|
| Semantic | Long-term knowledge | Facts, concepts, learned information |
| Episodic | Event memory | Past experiences, what happened when |
| Working | Short-term | Active task context, temporary data |
| Shared | Collective memory | Team knowledge, shared state |
| Procedural | Skill memory | How-to knowledge, learned procedures |

---

## Memory Types

```python
from agentic.memory.base_memory import MemoryType, MemoryImportance

# Memory type classification
MemoryType.EPISODIC    # Event-based memories
MemoryType.SEMANTIC    # Knowledge and facts
MemoryType.WORKING     # Short-term task context
MemoryType.SHARED      # Shared between agents
MemoryType.PROCEDURAL  # How-to knowledge

# Importance levels
MemoryImportance.LOW       # Routine, can be forgotten
MemoryImportance.MEDIUM    # Standard importance
MemoryImportance.HIGH      # Important, retain longer
MemoryImportance.CRITICAL  # Must not be forgotten
```

---

## Memory Entry

The `MemoryEntry` is the fundamental unit of storage:

```python
from agentic.memory.base_memory import MemoryEntry, MemoryType, MemoryImportance
from uuid import uuid4

entry = MemoryEntry(
    agent_id=agent.agent_id,
    memory_type=MemoryType.SEMANTIC,
    content="Python is a high-level programming language",

    # Importance and relevance
    importance=MemoryImportance.HIGH,
    relevance_score=0.85,

    # Organization
    tags=["programming", "python", "languages"],
    metadata={"source": "learning", "confidence": 0.9},

    # Temporal
    expires_at=None,  # None = never expires

    # Decay (for gradual forgetting)
    decay_rate=0.01,  # Strength decreases over time
    current_strength=1.0,

    # Relationships
    related_memories=[other_memory_id]
)
```

### Entry Properties

| Property | Type | Description |
|----------|------|-------------|
| `memory_id` | `UUID` | Unique identifier |
| `agent_id` | `UUID` | Owning agent |
| `memory_type` | `MemoryType` | Classification |
| `content` | `str` | Stored information |
| `importance` | `MemoryImportance` | Importance level |
| `relevance_score` | `float` | Query relevance (0-1) |
| `tags` | `List[str]` | Organizational tags |
| `metadata` | `Dict` | Additional data |
| `created_at` | `datetime` | Creation time |
| `last_accessed` | `datetime` | Last access time |
| `access_count` | `int` | Number of accesses |
| `decay_rate` | `float` | Forgetting rate |
| `current_strength` | `float` | Current memory strength |
| `embedding` | `List[float]` | Vector representation |

### Entry Methods

```python
# Update access statistics
entry.update_access()
print(f"Access count: {entry.access_count}")

# Apply time-based decay
entry.apply_decay(time_delta_hours=24)
print(f"Strength after 24h: {entry.current_strength}")

# Check expiration
if entry.is_expired():
    print("Memory has expired")

# Check if should consolidate to long-term
if entry.should_consolidate():
    await semantic_memory.store(entry)
```

---

## Memory Operations

### Storing Memories

```python
from agentic.memory.semantic_memory import SemanticMemory

memory = SemanticMemory()

# Store a single entry
await memory.store(entry)

# Store multiple entries
entries = [entry1, entry2, entry3]
for e in entries:
    await memory.store(e)
```

### Retrieving Memories

```python
# Get by ID
entry = await memory.retrieve(memory_id)

# Get multiple by IDs
entries = await memory.retrieve_batch([id1, id2, id3])
```

### Searching Memories

```python
from agentic.memory.base_memory import MemoryQuery

# Create a search query
query = MemoryQuery(
    query_text="programming languages",
    memory_types=[MemoryType.SEMANTIC],
    min_relevance=0.5,
    max_results=10,
    tags=["python"],
    metadata={"source": "learning"}
)

# Execute search
results = await memory.search(query)

for result in results:
    print(f"Content: {result.content}")
    print(f"Score: {result.relevance_score}")
    print(f"Rank: {result.rank}")
```

### Deleting Memories

```python
# Delete by ID
await memory.delete(memory_id)

# Delete by query
await memory.delete_by_query(query)

# Clear all memories for an agent
await memory.clear(agent_id)
```

---

## Semantic Memory

Long-term knowledge storage with semantic search capabilities.

```python
from agentic.memory.semantic_memory import SemanticMemory

# Initialize
semantic = SemanticMemory()

# Store knowledge
knowledge = MemoryEntry(
    agent_id=agent.agent_id,
    memory_type=MemoryType.SEMANTIC,
    content="Machine learning is a subset of artificial intelligence",
    importance=MemoryImportance.HIGH,
    tags=["ML", "AI", "concepts"]
)
await semantic.store(knowledge)

# Semantic search (finds related concepts)
results = await semantic.search(MemoryQuery(
    query_text="AI technologies",
    max_results=5
))
```

### Features

- **Semantic Search**: Finds conceptually related memories
- **Embedding Support**: Vector representations for similarity
- **Persistence**: Long-term storage
- **Consolidation**: Strengthens frequently accessed memories

---

## Episodic Memory

Event-based memory with temporal ordering.

```python
from agentic.memory.episodic_memory import EpisodicMemory

# Initialize with capacity
episodic = EpisodicMemory(max_episodes=1000)

# Store an event
event = MemoryEntry(
    agent_id=agent.agent_id,
    memory_type=MemoryType.EPISODIC,
    content="Completed data analysis task for user request #123",
    importance=MemoryImportance.MEDIUM,
    metadata={
        "event_type": "task_completion",
        "task_id": "123",
        "duration_seconds": 45
    }
)
await episodic.store(event)

# Get recent events
recent = await episodic.get_recent(count=10)

# Search by time range
from datetime import datetime, timedelta

results = await episodic.search(MemoryQuery(
    query_text="data analysis",
    time_range_start=datetime.utcnow() - timedelta(days=7),
    time_range_end=datetime.utcnow()
))
```

### Features

- **Temporal Ordering**: Events stored in chronological order
- **Time-Based Queries**: Search by time range
- **Capacity Management**: Automatic cleanup of old events
- **Event Correlation**: Link related events

---

## Working Memory

Short-term memory for active task context.

```python
from agentic.memory.working_memory import WorkingMemory

# Initialize with capacity
working = WorkingMemory(capacity=100)

# Store task context
context = MemoryEntry(
    agent_id=agent.agent_id,
    memory_type=MemoryType.WORKING,
    content="Current task: Analyze customer feedback",
    importance=MemoryImportance.HIGH,
    metadata={
        "task_id": "456",
        "step": 2,
        "total_steps": 5
    }
)
await working.store(context)

# Get all current context
all_context = await working.get_context()

# Clear working memory (after task completion)
await working.clear(agent.agent_id)
```

### Features

- **Limited Capacity**: Automatically evicts old entries
- **Fast Access**: Optimized for frequent reads/writes
- **Task Scoping**: Context isolated per task
- **Auto-Cleanup**: Entries expire after task completion

---

## Shared Memory

Memory accessible by multiple agents for collaboration.

```python
from agentic.memory.shared_memory import SharedMemory

# Initialize shared memory
shared = SharedMemory()

# Store shared knowledge with namespace
shared_entry = MemoryEntry(
    agent_id=agent.agent_id,
    memory_type=MemoryType.SHARED,
    content="Team project deadline: December 15th",
    importance=MemoryImportance.HIGH,
    metadata={
        "namespace": "project-alpha",
        "visibility": "team"
    }
)
await shared.store(shared_entry)

# Search within namespace
results = await shared.search(MemoryQuery(
    query_text="deadline",
    metadata={"namespace": "project-alpha"}
))

# All agents in namespace can access
for agent in team_agents:
    agent_results = await shared.search(MemoryQuery(
        metadata={"namespace": "project-alpha"}
    ))
```

### Features

- **Namespace Isolation**: Separate shared spaces
- **Access Control**: Control who can read/write
- **Conflict Resolution**: Handle concurrent writes
- **Synchronization**: Keep all agents updated

---

## Memory Manager

Unified interface for all memory types.

```python
from agentic.memory.memory_manager import MemoryManager

# Initialize manager with all memory types
manager = MemoryManager(
    semantic_memory=SemanticMemory(),
    episodic_memory=EpisodicMemory(),
    working_memory=WorkingMemory(),
    shared_memory=SharedMemory()
)

# Store (automatically routes to correct memory type)
await manager.store(entry)

# Search across all memory types
results = await manager.search(MemoryQuery(
    query_text="project deadline",
    memory_types=[MemoryType.SEMANTIC, MemoryType.SHARED]
))

# Get statistics
stats = await manager.get_statistics()
print(f"Total memories: {stats['total']}")
print(f"By type: {stats['by_type']}")
```

---

## Vector Store

Embedding-based storage for semantic search.

```python
from agentic.memory.vector_store import VectorStore

# Initialize vector store
vector_store = VectorStore(dimension=384)

# Store with embedding
await vector_store.store(
    memory_id=entry.memory_id,
    embedding=entry.embedding,
    metadata={"content": entry.content}
)

# Search by embedding
similar = await vector_store.search(
    query_embedding=query_vector,
    top_k=10,
    min_similarity=0.7
)

for result in similar:
    print(f"ID: {result.memory_id}, Similarity: {result.similarity}")
```

---

## Memory Patterns

### Pattern 1: Learning from Experience

```python
async def learn_from_task(agent, task, result):
    """Store task experience for future reference."""

    # Store episode
    episode = MemoryEntry(
        agent_id=agent.agent_id,
        memory_type=MemoryType.EPISODIC,
        content=f"Task: {task.description}, Outcome: {result.status}",
        importance=MemoryImportance.MEDIUM if result.success else MemoryImportance.HIGH,
        metadata={
            "task_type": task.type,
            "duration": result.duration,
            "success": result.success
        }
    )
    await episodic.store(episode)

    # Extract and store knowledge
    if result.success and result.insights:
        knowledge = MemoryEntry(
            agent_id=agent.agent_id,
            memory_type=MemoryType.SEMANTIC,
            content=result.insights,
            importance=MemoryImportance.HIGH,
            tags=[task.type, "learned"]
        )
        await semantic.store(knowledge)
```

### Pattern 2: Context-Aware Retrieval

```python
async def get_relevant_context(agent, current_task):
    """Retrieve relevant memories for current task."""

    # Get working memory context
    working_context = await working.get_context()

    # Search semantic memory for related knowledge
    knowledge = await semantic.search(MemoryQuery(
        query_text=current_task.description,
        max_results=5,
        min_relevance=0.6
    ))

    # Search episodic memory for similar past tasks
    past_tasks = await episodic.search(MemoryQuery(
        query_text=current_task.description,
        metadata={"task_type": current_task.type},
        max_results=3
    ))

    return {
        "current": working_context,
        "knowledge": knowledge,
        "past_experience": past_tasks
    }
```

### Pattern 3: Memory Consolidation

```python
async def consolidate_memories(agent):
    """Move important working memories to long-term storage."""

    # Get working memory entries
    working_entries = await working.search(MemoryQuery(
        agent_id=agent.agent_id
    ))

    for entry in working_entries:
        if entry.memory.should_consolidate():
            # Create semantic memory from working memory
            consolidated = MemoryEntry(
                agent_id=agent.agent_id,
                memory_type=MemoryType.SEMANTIC,
                content=entry.content,
                importance=entry.memory.importance,
                tags=entry.memory.tags,
                metadata={
                    **entry.memory.metadata,
                    "consolidated_from": "working",
                    "original_access_count": entry.memory.access_count
                }
            )
            await semantic.store(consolidated)

            # Remove from working memory
            await working.delete(entry.memory.memory_id)
```

### Pattern 4: Collaborative Memory

```python
async def share_discovery(agent, discovery, team_namespace):
    """Share a discovery with the team."""

    shared_memory = MemoryEntry(
        agent_id=agent.agent_id,
        memory_type=MemoryType.SHARED,
        content=discovery,
        importance=MemoryImportance.HIGH,
        metadata={
            "namespace": team_namespace,
            "discoverer": str(agent.agent_id),
            "discovery_time": datetime.utcnow().isoformat()
        }
    )
    await shared.store(shared_memory)

    # Notify team members
    for member in get_team_members(team_namespace):
        await notify_agent(member, "new_discovery", shared_memory.memory_id)
```

---

## Best Practices

### 1. Choose the Right Memory Type

```python
# Facts and knowledge → Semantic
await semantic.store(MemoryEntry(
    memory_type=MemoryType.SEMANTIC,
    content="API rate limit is 1000 requests/hour"
))

# Events and experiences → Episodic
await episodic.store(MemoryEntry(
    memory_type=MemoryType.EPISODIC,
    content="Rate limit exceeded at 14:30 UTC"
))

# Active task context → Working
await working.store(MemoryEntry(
    memory_type=MemoryType.WORKING,
    content="Current request count: 950"
))
```

### 2. Use Appropriate Importance Levels

```python
# Critical information
MemoryEntry(importance=MemoryImportance.CRITICAL)  # Security keys, critical errors

# High importance
MemoryEntry(importance=MemoryImportance.HIGH)  # Business rules, learned insights

# Medium importance
MemoryEntry(importance=MemoryImportance.MEDIUM)  # Standard operations

# Low importance
MemoryEntry(importance=MemoryImportance.LOW)  # Debug info, routine logs
```

### 3. Add Meaningful Metadata

```python
entry = MemoryEntry(
    content="User prefers dark mode",
    metadata={
        "source": "user_preference",
        "confidence": 0.95,
        "user_id": "user123",
        "observed_at": datetime.utcnow().isoformat()
    }
)
```

### 4. Use Tags for Organization

```python
entry = MemoryEntry(
    content="Database connection timeout: 30 seconds",
    tags=["configuration", "database", "timeout", "infrastructure"]
)

# Later, search by tag
results = await memory.search(MemoryQuery(tags=["configuration"]))
```

### 5. Implement Memory Cleanup

```python
async def cleanup_old_memories(agent, days_threshold=30):
    """Remove old, low-importance memories."""

    cutoff = datetime.utcnow() - timedelta(days=days_threshold)

    # Query old, low-importance memories
    old_memories = await memory.search(MemoryQuery(
        agent_id=agent.agent_id,
        time_range_end=cutoff,
        min_importance=None  # Include low importance
    ))

    for result in old_memories:
        if result.memory.importance == MemoryImportance.LOW:
            await memory.delete(result.memory.memory_id)
```

---

[← Back to Index](INDEX.md)
