"""
Converters between MemoryEntry and StoredEntry.

Provides conversion utilities for storage backend integration.
"""

from datetime import datetime
from typing import Optional
from uuid import UUID

from agentic.memory.base_memory import MemoryEntry, MemoryImportance, MemoryType
from agentic.memory.storage.base import StoredEntry


def memory_entry_to_stored(entry: MemoryEntry) -> StoredEntry:
    """
    Convert a MemoryEntry to a StoredEntry for storage.

    Args:
        entry: MemoryEntry to convert

    Returns:
        StoredEntry suitable for storage backends
    """
    return StoredEntry(
        id=str(entry.memory_id),
        agent_id=str(entry.agent_id),
        memory_type=entry.memory_type.value,
        content=entry.content,
        metadata=entry.metadata,
        importance=entry.importance.value,
        relevance_score=entry.relevance_score,
        access_count=entry.access_count,
        tags=entry.tags,
        created_at=entry.created_at,
        last_accessed=entry.last_accessed,
        expires_at=entry.expires_at,
        decay_rate=entry.decay_rate,
        current_strength=entry.current_strength,
        embedding=entry.embedding,
        related_memories=[str(mid) for mid in entry.related_memories],
    )


def stored_to_memory_entry(stored: StoredEntry) -> MemoryEntry:
    """
    Convert a StoredEntry back to a MemoryEntry.

    Args:
        stored: StoredEntry from storage

    Returns:
        MemoryEntry for use in memory classes
    """
    return MemoryEntry(
        memory_id=UUID(stored.id),
        agent_id=UUID(stored.agent_id),
        memory_type=MemoryType(stored.memory_type),
        content=stored.content,
        metadata=stored.metadata,
        importance=MemoryImportance(stored.importance),
        relevance_score=stored.relevance_score,
        access_count=stored.access_count,
        tags=stored.tags,
        created_at=stored.created_at,
        last_accessed=stored.last_accessed,
        expires_at=stored.expires_at,
        decay_rate=stored.decay_rate,
        current_strength=stored.current_strength,
        embedding=stored.embedding,
        related_memories=[UUID(mid) for mid in stored.related_memories],
    )
