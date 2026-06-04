"""
Storage backends for memory persistence.

Provides:
- Abstract storage interface
- Redis backend for fast, ephemeral storage
- PostgreSQL backend for persistent storage
- In-memory backend for testing
- Converters between MemoryEntry and StoredEntry

Note: Redis and PostgreSQL backends are lazy-loaded to avoid import
errors when their dependencies are not installed.
"""

from agentic.memory.storage.base import (
    StorageBackend,
    StorageConfig,
    StorageType,
    StoredEntry,
)
from agentic.memory.storage.memory_backend import InMemoryBackend

# Lazy imports for backends that require external dependencies
_RedisBackend = None
_PostgresBackend = None


def _get_redis_backend():
    """Lazy-load RedisBackend to avoid import errors."""
    global _RedisBackend
    if _RedisBackend is None:
        from agentic.memory.storage.redis_backend import RedisBackend
        _RedisBackend = RedisBackend
    return _RedisBackend


def _get_postgres_backend():
    """Lazy-load PostgresBackend to avoid import errors."""
    global _PostgresBackend
    if _PostgresBackend is None:
        from agentic.memory.storage.postgres_backend import PostgresBackend
        _PostgresBackend = PostgresBackend
    return _PostgresBackend


# Property-like access for backwards compatibility
@property
def RedisBackend():
    """RedisBackend class (lazy-loaded)."""
    return _get_redis_backend()


@property
def PostgresBackend():
    """PostgresBackend class (lazy-loaded)."""
    return _get_postgres_backend()


__all__ = [
    "StorageBackend",
    "StorageConfig",
    "StorageType",
    "StoredEntry",
    "InMemoryBackend",
    "create_storage_backend",
]


def create_storage_backend(
    storage_type: StorageType,
    config: StorageConfig = None,
) -> StorageBackend:
    """
    Factory function to create storage backends.

    Args:
        storage_type: Type of storage backend
        config: Backend configuration

    Returns:
        Configured storage backend instance

    Raises:
        ImportError: If required backend dependencies are not installed
        ValueError: If unknown storage type is specified
    """
    config = config or StorageConfig()

    if storage_type == StorageType.MEMORY:
        return InMemoryBackend(config)
    elif storage_type == StorageType.REDIS:
        RedisBackendClass = _get_redis_backend()
        return RedisBackendClass(config)
    elif storage_type == StorageType.POSTGRES:
        PostgresBackendClass = _get_postgres_backend()
        return PostgresBackendClass(config)
    else:
        raise ValueError(f"Unknown storage type: {storage_type}")
