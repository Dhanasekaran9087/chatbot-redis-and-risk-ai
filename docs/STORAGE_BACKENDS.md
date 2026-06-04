# Storage Backends for Memory Persistence

This document describes the Redis and PostgreSQL storage backends for the Agentic AI Framework's memory system.

## Overview

The memory system supports three storage backends:

| Backend    | Use Case                           | Memory Types              |
|------------|------------------------------------|--------------------------  |
| Memory     | Testing, development               | All (default)             |
| Redis      | Fast ephemeral storage             | WorkingMemory, SharedMemory |
| PostgreSQL | Persistent long-term storage       | SemanticMemory, EpisodicMemory |

## Quick Start

### 1. Install Dependencies

```bash
pip install redis asyncpg sqlalchemy[asyncio]
```

Dependencies are already in `requirements.txt`:
- `redis>=5.0.0`
- `sqlalchemy>=2.0.0`
- `asyncpg>=0.29.0`

### 2. Configure Environment

Create a `.env` file or set environment variables:

```env
# Redis Configuration
REDIS_URL=redis://localhost:6379/0

# PostgreSQL Configuration
POSTGRES_URL=postgresql+asyncpg://user:password@localhost:5432/agentic_framework
```

### 3. Use Factory Functions

```python
from agentic.memory import (
    create_working_memory,
    create_shared_memory,
    create_semantic_memory,
    create_episodic_memory,
    create_all_memories,
)

# Create all memories with configured backends
memories = create_all_memories(agent_id=my_agent_id)

# Initialize them
await memories["working"].initialize()
await memories["shared"].initialize()
await memories["semantic"].initialize()
await memories["episodic"].initialize()
```

---

## PostgreSQL Setup

### Database Schema

The PostgreSQL backend uses SQLAlchemy ORM with automatic table creation. When you call `initialize()`, the following table is created:

```sql
CREATE TABLE memory_entries (
    id VARCHAR(36) PRIMARY KEY,
    agent_id VARCHAR(36) NOT NULL,
    memory_type VARCHAR(50) NOT NULL,
    content TEXT NOT NULL,
    metadata JSONB DEFAULT '{}',
    importance VARCHAR(20) DEFAULT 'medium',
    relevance_score FLOAT DEFAULT 0.5,
    access_count INTEGER DEFAULT 0,
    tags VARCHAR[] DEFAULT '{}',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_accessed TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP,
    decay_rate FLOAT DEFAULT 0.0,
    current_strength FLOAT DEFAULT 1.0,
    embedding FLOAT[],
    related_memories VARCHAR[] DEFAULT '{}'
);

-- Indexes for optimal query performance
CREATE INDEX idx_agent_type ON memory_entries (agent_id, memory_type);
CREATE INDEX idx_created_at ON memory_entries (created_at);
CREATE INDEX idx_importance ON memory_entries (importance);
CREATE INDEX idx_agent_id ON memory_entries (agent_id);
CREATE INDEX idx_memory_type ON memory_entries (memory_type);
```

### Manual Database Setup (Optional)

If you prefer to create the database manually:

```sql
-- Create database
CREATE DATABASE agentic_framework;

-- Connect to database
\c agentic_framework

-- Create table (or let SQLAlchemy auto-create it)
CREATE TABLE memory_entries (
    id VARCHAR(36) PRIMARY KEY,
    agent_id VARCHAR(36) NOT NULL,
    memory_type VARCHAR(50) NOT NULL,
    content TEXT NOT NULL,
    metadata JSONB DEFAULT '{}',
    importance VARCHAR(20) DEFAULT 'medium',
    relevance_score FLOAT DEFAULT 0.5,
    access_count INTEGER DEFAULT 0,
    tags VARCHAR[] DEFAULT ARRAY[]::VARCHAR[],
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_accessed TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP,
    decay_rate FLOAT DEFAULT 0.0,
    current_strength FLOAT DEFAULT 1.0,
    embedding FLOAT[],
    related_memories VARCHAR[] DEFAULT ARRAY[]::VARCHAR[]
);

-- Create indexes
CREATE INDEX idx_agent_type ON memory_entries (agent_id, memory_type);
CREATE INDEX idx_created_at ON memory_entries (created_at);
CREATE INDEX idx_importance ON memory_entries (importance);
```

### PostgreSQL Configuration

In `config/settings.py`:

```python
# PostgreSQL connection URL (async driver)
postgres_url: str = "postgresql+asyncpg://user:password@localhost:5432/agentic_framework"

# Connection pool settings
postgres_memory_pool_size: int = 5      # Base pool size
postgres_memory_max_overflow: int = 10   # Extra connections allowed

# Memory type backends
semantic_memory_backend: str = "postgres"
episodic_memory_backend: str = "postgres"
```

### PostgreSQL Usage Example

```python
from agentic.memory.storage import PostgresBackend, StorageConfig, StoredEntry

# Create backend
config = StorageConfig(
    postgres_url="postgresql+asyncpg://user:pass@localhost:5432/mydb",
    postgres_pool_size=5,
    postgres_max_overflow=10,
)
backend = PostgresBackend(config)

# Initialize (creates tables automatically)
await backend.initialize()

# Store an entry
entry = StoredEntry(
    id="123e4567-e89b-12d3-a456-426614174000",
    agent_id="agent-001",
    memory_type="semantic",
    content="Python is a programming language.",
    metadata={"source": "wikipedia", "confidence": 0.95},
    importance="high",
    tags=["programming", "python"],
)
await backend.store(entry)

# Retrieve
retrieved = await backend.retrieve(entry.id)

# Search
results = await backend.search(
    query="programming language",
    agent_id="agent-001",
    memory_type="semantic",
    limit=10,
)

# Get statistics
stats = await backend.get_statistics()
print(stats)
# {'backend': 'postgres', 'total_entries': 150, 'by_type': {'semantic': 100, 'episodic': 50}, ...}

# Cleanup expired entries
deleted = await backend.cleanup_expired()

# Shutdown
await backend.shutdown()
```

---

## Redis Setup

### Key Structure

The Redis backend uses the following key structure:

```
{prefix}entry:{entry_id}           - Entry data (JSON string)
{prefix}index:agent:{agent_id}     - Set of entry IDs for an agent
{prefix}index:type:{memory_type}   - Set of entry IDs for a memory type
{prefix}index:tag:{tag}            - Set of entry IDs with a tag
{prefix}all_entries                - Set of all entry IDs
{prefix}channel:{channel_name}     - Pub/sub channels
```

Default prefix: `memory:`

### Redis Configuration

In `config/settings.py`:

```python
# Redis connection URL
redis_url: str = "redis://localhost:6379/0"

# Memory storage settings
redis_memory_prefix: str = "memory:"
redis_memory_ttl_seconds: Optional[int] = None  # None = no expiry

# Memory type backends
working_memory_backend: str = "redis"
shared_memory_backend: str = "redis"
```

### Redis Data Format

Each entry is stored as a JSON string:

```json
{
    "id": "123e4567-e89b-12d3-a456-426614174000",
    "agent_id": "agent-001",
    "memory_type": "working",
    "content": "Current task context...",
    "metadata": {"task_id": "task-123"},
    "importance": "high",
    "relevance_score": 0.8,
    "access_count": 5,
    "tags": ["context", "active"],
    "created_at": "2024-01-15T10:30:00",
    "last_accessed": "2024-01-15T10:35:00",
    "expires_at": null,
    "decay_rate": 0.1,
    "current_strength": 0.95,
    "embedding": null,
    "related_memories": []
}
```

### Redis Usage Example

```python
from agentic.memory.storage import RedisBackend, StorageConfig, StoredEntry

# Create backend
config = StorageConfig(
    redis_url="redis://localhost:6379/0",
    redis_prefix="myapp:memory:",
    redis_ttl_seconds=3600,  # 1 hour TTL
)
backend = RedisBackend(config)

# Initialize
await backend.initialize()

# Store an entry
entry = StoredEntry(
    id="123e4567-e89b-12d3-a456-426614174000",
    agent_id="agent-001",
    memory_type="working",
    content="User asked about Python functions.",
    tags=["conversation", "python"],
)
await backend.store(entry)

# Store with custom TTL
await backend.set_with_ttl(entry, ttl_seconds=300)  # 5 minutes

# List entries
entries = await backend.list_entries(
    agent_id="agent-001",
    memory_type="working",
    limit=10,
)

# Get statistics
stats = await backend.get_statistics()
print(stats)
# {'backend': 'redis', 'total_entries': 25, 'used_memory': '1.5M', ...}

# Pub/Sub for real-time updates
await backend.publish("memory_updates", "new entry added")
pubsub = await backend.subscribe("memory_updates")

# Shutdown
await backend.shutdown()
```

---

## Configuration Reference

### Full Settings Example

```python
# config/settings.py

class Settings(BaseSettings):
    # ============================================
    # Memory Storage Backend Selection
    # ============================================
    # Options: "memory" (in-memory), "redis", "postgres"
    working_memory_backend: str = "redis"
    shared_memory_backend: str = "redis"
    semantic_memory_backend: str = "postgres"
    episodic_memory_backend: str = "postgres"

    # ============================================
    # Redis Settings
    # ============================================
    redis_url: str = "redis://localhost:6379/0"
    redis_memory_prefix: str = "memory:"
    redis_memory_ttl_seconds: Optional[int] = None  # None = no expiry

    # ============================================
    # PostgreSQL Settings
    # ============================================
    postgres_url: str = "postgresql+asyncpg://postgres:postgres@localhost:5432/agentic_framework"
    postgres_memory_pool_size: int = 5
    postgres_memory_max_overflow: int = 10

    # ============================================
    # Memory Size Settings
    # ============================================
    working_memory_size: int = 10       # Max entries in working memory
    episodic_memory_ttl_days: int = 90  # Default TTL for episodic memories
```

### Environment Variables

```bash
# Redis
export REDIS_URL="redis://localhost:6379/0"
export REDIS_MEMORY_PREFIX="memory:"
export REDIS_MEMORY_TTL_SECONDS=""  # Empty for no expiry

# PostgreSQL
export POSTGRES_URL="postgresql+asyncpg://user:pass@localhost:5432/db"
export POSTGRES_MEMORY_POOL_SIZE="5"
export POSTGRES_MEMORY_MAX_OVERFLOW="10"

# Backend Selection
export WORKING_MEMORY_BACKEND="redis"
export SHARED_MEMORY_BACKEND="redis"
export SEMANTIC_MEMORY_BACKEND="postgres"
export EPISODIC_MEMORY_BACKEND="postgres"
```

---

## Using with Memory Classes

### Direct Backend Injection

```python
from agentic.memory import WorkingMemory, SemanticMemory
from agentic.memory.storage import create_storage_backend, StorageType, StorageConfig

# Create Redis backend for working memory
redis_config = StorageConfig(redis_url="redis://localhost:6379/0")
redis_backend = create_storage_backend(StorageType.REDIS, redis_config)

working_memory = WorkingMemory(
    agent_id=my_agent_id,
    capacity=20,
    storage_backend=redis_backend,
)
await working_memory.initialize()

# Create PostgreSQL backend for semantic memory
postgres_config = StorageConfig(postgres_url="postgresql+asyncpg://...")
postgres_backend = create_storage_backend(StorageType.POSTGRES, postgres_config)

semantic_memory = SemanticMemory(
    agent_id=my_agent_id,
    storage_backend=postgres_backend,
)
await semantic_memory.initialize()
```

### Using Factory Functions (Recommended)

```python
from agentic.memory import create_all_memories

# Uses settings from config/settings.py
memories = create_all_memories(agent_id=my_agent_id)

# Initialize all
for name, memory in memories.items():
    await memory.initialize()

# Use memories
await memories["working"].store(content="Current context...")
await memories["semantic"].store(content="Python is a programming language.")
```

### Disabling Backends for Testing

```python
from agentic.memory import create_working_memory

# Disable backend for unit tests
working_memory = create_working_memory(
    agent_id=test_agent_id,
    use_backend=False,  # Uses in-memory only
)
```

---

## Maintenance

### PostgreSQL Maintenance

```python
# Cleanup expired entries
backend = PostgresBackend(config)
await backend.initialize()

expired_count = await backend.cleanup_expired()
print(f"Cleaned up {expired_count} expired entries")

# Vacuum to reclaim storage (run periodically)
await backend.vacuum()
```

### Redis Maintenance

Redis handles expiration automatically via TTL. For manual cleanup:

```python
# Clear all entries for an agent
await backend.clear(agent_id="agent-001")

# Clear all entries of a type
await backend.clear(memory_type="working")
```

---

## Troubleshooting

### PostgreSQL Connection Issues

```
Error: asyncpg.exceptions.ConnectionDoesNotExistError
```

**Solution:** Ensure PostgreSQL is running and the URL is correct:
```bash
# Test connection
psql postgresql://user:pass@localhost:5432/agentic_framework
```

### Redis Connection Issues

```
Error: redis.exceptions.ConnectionError
```

**Solution:** Ensure Redis is running:
```bash
# Start Redis
redis-server

# Test connection
redis-cli ping
```

### Import Errors

```
ModuleNotFoundError: No module named 'redis'
```

**Solution:** Install dependencies:
```bash
pip install redis asyncpg sqlalchemy[asyncio]
```

---

## Performance Considerations

### Redis
- **Best for:** High-frequency reads/writes, temporary data, shared state
- **Latency:** Sub-millisecond
- **Persistence:** Optional (RDB/AOF)
- **Scaling:** Redis Cluster for horizontal scaling

### PostgreSQL
- **Best for:** Long-term storage, complex queries, ACID compliance
- **Latency:** Milliseconds
- **Persistence:** Full ACID compliance
- **Scaling:** Read replicas, partitioning

### Recommended Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        Agent                                 │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  ┌─────────────┐     ┌─────────────┐                       │
│  │   Working   │     │   Shared    │                       │
│  │   Memory    │     │   Memory    │                       │
│  └──────┬──────┘     └──────┬──────┘                       │
│         │                    │                              │
│         └────────┬───────────┘                              │
│                  ▼                                          │
│         ┌───────────────┐                                  │
│         │     Redis     │  ◄── Fast, ephemeral storage     │
│         └───────────────┘                                  │
│                                                             │
│  ┌─────────────┐     ┌─────────────┐                       │
│  │  Semantic   │     │  Episodic   │                       │
│  │   Memory    │     │   Memory    │                       │
│  └──────┬──────┘     └──────┬──────┘                       │
│         │                    │                              │
│         └────────┬───────────┘                              │
│                  ▼                                          │
│         ┌───────────────┐                                  │
│         │  PostgreSQL   │  ◄── Persistent, long-term       │
│         └───────────────┘                                  │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```
