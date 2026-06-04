"""
Memory factory for creating memory instances with configured storage backends.

This module provides factory functions that create memory instances
with the appropriate storage backends based on configuration settings.
"""

from typing import Optional
from uuid import UUID

from config.settings import get_settings
from agentic.memory.storage import (
    StorageBackend,
    StorageConfig,
    StorageType,
    create_storage_backend,
)
from agentic.memory.working_memory import WorkingMemory
from agentic.memory.shared_memory import SharedMemory
from agentic.memory.semantic_memory import SemanticMemory
from agentic.memory.episodic_memory import EpisodicMemory
from agentic.memory.vector_store import BaseVectorStore


def _get_storage_type(backend_name: str) -> StorageType:
    """Convert backend name string to StorageType enum."""
    mapping = {
        "memory": StorageType.MEMORY,
        "redis": StorageType.REDIS,
        "postgres": StorageType.POSTGRES,
    }
    return mapping.get(backend_name.lower(), StorageType.MEMORY)


def _create_storage_config() -> StorageConfig:
    """Create storage configuration from settings."""
    settings = get_settings()

    return StorageConfig(
        redis_url=settings.redis_url,
        redis_prefix=settings.redis_memory_prefix,
        redis_ttl_seconds=settings.redis_memory_ttl_seconds,
        postgres_url=settings.postgres_url,
        postgres_pool_size=settings.postgres_memory_pool_size,
        postgres_max_overflow=settings.postgres_memory_max_overflow,
    )


def create_working_memory(
    agent_id: Optional[UUID] = None,
    capacity: int = None,
    overflow_handler=None,
    use_backend: bool = True,
) -> WorkingMemory:
    """
    Create a WorkingMemory instance with configured storage backend.

    Args:
        agent_id: Optional agent ID
        capacity: Memory capacity (defaults to settings.working_memory_size)
        overflow_handler: Optional memory for overflow entries
        use_backend: Whether to use configured storage backend

    Returns:
        Configured WorkingMemory instance
    """
    settings = get_settings()
    capacity = capacity or settings.working_memory_size

    storage_backend = None
    if use_backend:
        storage_type = _get_storage_type(settings.working_memory_backend)
        if storage_type != StorageType.MEMORY:
            config = _create_storage_config()
            storage_backend = create_storage_backend(storage_type, config)

    return WorkingMemory(
        agent_id=agent_id,
        capacity=capacity,
        overflow_handler=overflow_handler,
        storage_backend=storage_backend,
    )


def create_shared_memory(
    agent_id: Optional[UUID] = None,
    use_backend: bool = True,
) -> SharedMemory:
    """
    Create a SharedMemory instance with configured storage backend.

    Args:
        agent_id: Optional agent ID
        use_backend: Whether to use configured storage backend

    Returns:
        Configured SharedMemory instance
    """
    settings = get_settings()

    storage_backend = None
    if use_backend:
        storage_type = _get_storage_type(settings.shared_memory_backend)
        if storage_type != StorageType.MEMORY:
            config = _create_storage_config()
            storage_backend = create_storage_backend(storage_type, config)

    return SharedMemory(
        agent_id=agent_id,
        storage_backend=storage_backend,
    )


def create_semantic_memory(
    agent_id: Optional[UUID] = None,
    vector_store: Optional[BaseVectorStore] = None,
    decay_rate: float = 0.01,
    use_backend: bool = True,
) -> SemanticMemory:
    """
    Create a SemanticMemory instance with configured storage backend.

    Args:
        agent_id: Optional agent ID
        vector_store: Optional vector store for embeddings
        decay_rate: Memory decay rate
        use_backend: Whether to use configured storage backend

    Returns:
        Configured SemanticMemory instance
    """
    settings = get_settings()

    storage_backend = None
    if use_backend:
        storage_type = _get_storage_type(settings.semantic_memory_backend)
        if storage_type != StorageType.MEMORY:
            config = _create_storage_config()
            storage_backend = create_storage_backend(storage_type, config)

    return SemanticMemory(
        agent_id=agent_id,
        vector_store=vector_store,
        decay_rate=decay_rate,
        storage_backend=storage_backend,
    )


def create_episodic_memory(
    agent_id: Optional[UUID] = None,
    vector_store: Optional[BaseVectorStore] = None,
    default_ttl_days: int = None,
    use_backend: bool = True,
) -> EpisodicMemory:
    """
    Create an EpisodicMemory instance with configured storage backend.

    Args:
        agent_id: Optional agent ID
        vector_store: Optional vector store for embeddings
        default_ttl_days: Default TTL in days (defaults to settings.episodic_memory_ttl_days)
        use_backend: Whether to use configured storage backend

    Returns:
        Configured EpisodicMemory instance
    """
    settings = get_settings()
    default_ttl_days = default_ttl_days or settings.episodic_memory_ttl_days

    storage_backend = None
    if use_backend:
        storage_type = _get_storage_type(settings.episodic_memory_backend)
        if storage_type != StorageType.MEMORY:
            config = _create_storage_config()
            storage_backend = create_storage_backend(storage_type, config)

    return EpisodicMemory(
        agent_id=agent_id,
        vector_store=vector_store,
        default_ttl_days=default_ttl_days,
        storage_backend=storage_backend,
    )


def create_all_memories(
    agent_id: Optional[UUID] = None,
    use_backend: bool = True,
) -> dict:
    """
    Create all memory types with configured storage backends.

    Args:
        agent_id: Optional agent ID (shared across all memories)
        use_backend: Whether to use configured storage backends

    Returns:
        Dictionary with 'working', 'shared', 'semantic', 'episodic' keys
    """
    episodic = create_episodic_memory(agent_id=agent_id, use_backend=use_backend)

    return {
        "working": create_working_memory(
            agent_id=agent_id,
            overflow_handler=episodic,
            use_backend=use_backend,
        ),
        "shared": create_shared_memory(agent_id=agent_id, use_backend=use_backend),
        "semantic": create_semantic_memory(agent_id=agent_id, use_backend=use_backend),
        "episodic": episodic,
    }
