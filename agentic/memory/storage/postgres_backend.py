"""
PostgreSQL storage backend for persistent memory storage.

Ideal for:
- Semantic memory (long-term knowledge)
- Episodic memory (event history)
- Persistent storage with ACID guarantees
"""

import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Column,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    Index,
    select,
    delete,
    func,
    and_,
    or_,
)
from sqlalchemy.dialects.postgresql import JSONB, ARRAY
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import declarative_base

from agentic.memory.storage.base import StorageBackend, StorageConfig, StoredEntry
from agentic.observability.logger import AgenticLogger


Base = declarative_base()


class MemoryEntryModel(Base):
    """SQLAlchemy model for memory entries."""

    __tablename__ = "memory_entries"

    # id = Column(String(36), primary_key=True)
    id = Column(String(255), primary_key=True, index=True)
    agent_id = Column(String(36), nullable=False, index=True)
    memory_type = Column(String(50), nullable=False, index=True)
    content = Column(Text, nullable=False)
    # metadata = Column(JSONB, default={})
    meta = Column("metadata", JSONB, nullable=False, default=dict)
    # metadata_ = Column("metadata", JSONB, default={})  # FIXED: Renamed to metadata_
    importance = Column(String(20), default="medium")
    relevance_score = Column(Float, default=0.5)
    access_count = Column(Integer, default=0)
    tags = Column(ARRAY(String), default=[])
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    last_accessed = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=True)
    decay_rate = Column(Float, default=0.0)
    current_strength = Column(Float, default=1.0)
    embedding = Column(ARRAY(Float), nullable=True)
    related_memories = Column(ARRAY(String), default=[])

    # Indexes for common queries
    __table_args__ = (
        Index("idx_agent_type", "agent_id", "memory_type"),
        Index("idx_created_at", "created_at"),
        Index("idx_importance", "importance"),
    )


class PostgresBackend(StorageBackend):
    """
    PostgreSQL storage backend.

    Features:
    - ACID-compliant persistent storage
    - Full-text search support
    - JSONB metadata queries
    - Connection pooling
    - Transactional operations
    """

    def __init__(self, config: StorageConfig = None):
        super().__init__(config or StorageConfig())
        self.logger = AgenticLogger(__name__)
        self._engine = None
        self._session_factory = None

    async def initialize(self) -> None:
        """Initialize PostgreSQL connection and create tables."""
        try:
            self._engine = create_async_engine(
                self.config.postgres_url,
                pool_size=self.config.postgres_pool_size,
                max_overflow=self.config.postgres_max_overflow,
                echo=False,
            )

            self._session_factory = async_sessionmaker(
                self._engine,
                class_=AsyncSession,
                expire_on_commit=False,
            )

            # Create tables if they don't exist
            async with self._engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)

            self._initialized = True
            self.logger.info("postgres_backend_initialized")
        except Exception as e:
            self.logger.error("postgres_backend_init_failed", error=str(e))
            raise

    async def shutdown(self) -> None:
        """Shutdown PostgreSQL connection."""
        if self._engine:
            await self._engine.dispose()
            self._engine = None
        self._initialized = False
        self.logger.info("postgres_backend_shutdown")

    def _to_model(self, entry: StoredEntry) -> MemoryEntryModel:
        """Convert StoredEntry to SQLAlchemy model."""
        return MemoryEntryModel(
            id=entry.id,
            agent_id=entry.agent_id,
            memory_type=entry.memory_type,
            content=entry.content,
            meta=entry.metadata,
            importance=entry.importance,
            relevance_score=entry.relevance_score,
            access_count=entry.access_count,
            tags=entry.tags,
            created_at=entry.created_at,
            last_accessed=entry.last_accessed,
            expires_at=entry.expires_at,
            decay_rate=entry.decay_rate,
            current_strength=entry.current_strength,
            embedding=entry.embedding,
            related_memories=entry.related_memories,
        )

    def _from_model(self, model: MemoryEntryModel) -> StoredEntry:
        """Convert SQLAlchemy model to StoredEntry."""
        return StoredEntry(
            id=model.id,
            agent_id=model.agent_id,
            memory_type=model.memory_type,
            content=model.content,
            metadata=model.meta or {},
            importance=model.importance,
            relevance_score=model.relevance_score,
            access_count=model.access_count,
            tags=model.tags or [],
            created_at=model.created_at,
            last_accessed=model.last_accessed,
            expires_at=model.expires_at,
            decay_rate=model.decay_rate,
            current_strength=model.current_strength,
            embedding=model.embedding,
            related_memories=model.related_memories or [],
        )

    async def store(self, entry: StoredEntry) -> bool:
        """Store a memory entry in PostgreSQL."""
        print("storeenterymete123",entry)
        if not self._session_factory:
            return False

        try:
            async with self._session_factory() as session:
                # Check if entry exists (upsert)
                result = await session.execute(
                    select(MemoryEntryModel).where(MemoryEntryModel.id == entry.id)
                )
                existing = result.scalar_one_or_none()

                if existing:
                    # Update existing
                    existing.content = entry.content
                    existing.metadata = entry.metadata
                    existing.importance = entry.importance
                    existing.relevance_score = entry.relevance_score
                    existing.access_count = entry.access_count
                    existing.tags = entry.tags
                    existing.last_accessed = entry.last_accessed
                    existing.expires_at = entry.expires_at
                    existing.decay_rate = entry.decay_rate
                    existing.current_strength = entry.current_strength
                    existing.embedding = entry.embedding
                    existing.related_memories = entry.related_memories
                else:
                    # Insert new
                    model = self._to_model(entry)
                    session.add(model)

                await session.commit()
                return True
        except Exception as e:
            self.logger.error("postgres_store_failed", error=str(e), entry_id=entry.id)
            return False

    async def retrieve(self, entry_id: str) -> Optional[StoredEntry]:
        """Retrieve a memory entry from PostgreSQL."""
        if not self._session_factory:
            return None

        try:
            async with self._session_factory() as session:
                result = await session.execute(
                    select(MemoryEntryModel).where(MemoryEntryModel.id == entry_id)
                )
                model = result.scalar_one_or_none()
                if model:
                    return self._from_model(model)
                return None
        except Exception as e:
            self.logger.error("postgres_retrieve_failed", error=str(e), entry_id=entry_id)
            return None

    async def delete(self, entry_id: str) -> bool:
        """Delete a memory entry from PostgreSQL."""
        if not self._session_factory:
            return False

        try:
            async with self._session_factory() as session:
                result = await session.execute(
                    delete(MemoryEntryModel).where(MemoryEntryModel.id == entry_id)
                )
                await session.commit()
                return result.rowcount > 0
        except Exception as e:
            self.logger.error("postgres_delete_failed", error=str(e), entry_id=entry_id)
            return False

    async def list_entries(
        self,
        agent_id: Optional[str] = None,
        memory_type: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[StoredEntry]:
        """List memory entries with optional filtering."""
        if not self._session_factory:
            return []

        try:
            async with self._session_factory() as session:
                query = select(MemoryEntryModel)

                conditions = []
                if agent_id:
                    conditions.append(MemoryEntryModel.agent_id == agent_id)
                if memory_type:
                    conditions.append(MemoryEntryModel.memory_type == memory_type)

                if conditions:
                    query = query.where(and_(*conditions))

                query = query.order_by(MemoryEntryModel.created_at.desc())
                query = query.offset(offset).limit(limit)

                result = await session.execute(query)
                models = result.scalars().all()

                return [self._from_model(m) for m in models]
        except Exception as e:
            self.logger.error("postgres_list_failed", error=str(e))
            return []

    async def search(
        self,
        query: str,
        agent_id: Optional[str] = None,
        memory_type: Optional[str] = None,
        tags: Optional[List[str]] = None,
        metadata_filter: Optional[Dict[str, Any]] = None,
        min_relevance: float = 0.0,
        limit: int = 10,
    ) -> List[StoredEntry]:
        """Search for memory entries using PostgreSQL full-text search."""
        if not self._session_factory:
            return []

        try:
            async with self._session_factory() as session:
                stmt = select(MemoryEntryModel)

                conditions = []

                # Agent filter
                if agent_id:
                    conditions.append(MemoryEntryModel.agent_id == agent_id)

                # Memory type filter
                if memory_type:
                    conditions.append(MemoryEntryModel.memory_type == memory_type)

                # Tags filter (any match)
                if tags:
                    conditions.append(MemoryEntryModel.tags.overlap(tags))

                # Metadata filter
                if metadata_filter:
                    for key, value in metadata_filter.items():
                        conditions.append(
                            MemoryEntryModel.metadata[key].astext == str(value)
                        )

                # Text search (simple ILIKE for now)
                if query:
                    conditions.append(
                        MemoryEntryModel.content.ilike(f"%{query}%")
                    )

                # Relevance filter
                if min_relevance > 0:
                    conditions.append(MemoryEntryModel.relevance_score >= min_relevance)

                if conditions:
                    stmt = stmt.where(and_(*conditions))

                stmt = stmt.order_by(MemoryEntryModel.relevance_score.desc())
                stmt = stmt.limit(limit)

                result = await session.execute(stmt)
                models = result.scalars().all()

                entries = []
                for model in models:
                    entry = self._from_model(model)
                    # Calculate simple relevance if query provided
                    if query and query.lower() in model.content.lower():
                        entry.relevance_score = max(entry.relevance_score, 0.8)
                    entries.append(entry)

                return entries
        except Exception as e:
            self.logger.error("postgres_search_failed", error=str(e))
            return []

    async def count(
        self,
        agent_id: Optional[str] = None,
        memory_type: Optional[str] = None,
    ) -> int:
        """Count entries matching criteria."""
        if not self._session_factory:
            return 0

        try:
            async with self._session_factory() as session:
                query = select(func.count(MemoryEntryModel.id))

                conditions = []
                if agent_id:
                    conditions.append(MemoryEntryModel.agent_id == agent_id)
                if memory_type:
                    conditions.append(MemoryEntryModel.memory_type == memory_type)

                if conditions:
                    query = query.where(and_(*conditions))

                result = await session.execute(query)
                return result.scalar() or 0
        except Exception as e:
            self.logger.error("postgres_count_failed", error=str(e))
            return 0

    async def clear(
        self,
        agent_id: Optional[str] = None,
        memory_type: Optional[str] = None,
    ) -> int:
        """Clear entries matching criteria."""
        if not self._session_factory:
            return 0

        try:
            async with self._session_factory() as session:
                stmt = delete(MemoryEntryModel)

                conditions = []
                if agent_id:
                    conditions.append(MemoryEntryModel.agent_id == agent_id)
                if memory_type:
                    conditions.append(MemoryEntryModel.memory_type == memory_type)

                if conditions:
                    stmt = stmt.where(and_(*conditions))

                result = await session.execute(stmt)
                await session.commit()
                return result.rowcount
        except Exception as e:
            self.logger.error("postgres_clear_failed", error=str(e))
            return 0

    async def update_access(self, entry_id: str) -> bool:
        """Update access statistics for an entry."""
        if not self._session_factory:
            return False

        try:
            async with self._session_factory() as session:
                result = await session.execute(
                    select(MemoryEntryModel).where(MemoryEntryModel.id == entry_id)
                )
                model = result.scalar_one_or_none()

                if model:
                    model.access_count += 1
                    model.last_accessed = datetime.utcnow()
                    await session.commit()
                    return True
                return False
        except Exception as e:
            self.logger.error("postgres_update_access_failed", error=str(e))
            return False

    async def get_statistics(self) -> Dict[str, Any]:
        """Get storage statistics."""
        if not self._session_factory:
            return {"backend": "postgres", "initialized": False}

        try:
            async with self._session_factory() as session:
                # Total count
                total_result = await session.execute(
                    select(func.count(MemoryEntryModel.id))
                )
                total = total_result.scalar() or 0

                # Count by type
                type_result = await session.execute(
                    select(
                        MemoryEntryModel.memory_type,
                        func.count(MemoryEntryModel.id)
                    ).group_by(MemoryEntryModel.memory_type)
                )
                by_type = {row[0]: row[1] for row in type_result}

                # Count by agent
                agent_result = await session.execute(
                    select(
                        MemoryEntryModel.agent_id,
                        func.count(MemoryEntryModel.id)
                    ).group_by(MemoryEntryModel.agent_id)
                )
                by_agent = {row[0]: row[1] for row in agent_result}

                return {
                    "backend": "postgres",
                    "total_entries": total,
                    "by_type": by_type,
                    "by_agent": by_agent,
                    "initialized": self._initialized,
                }
        except Exception as e:
            self.logger.error("postgres_stats_failed", error=str(e))
            return {"backend": "postgres", "initialized": False, "error": str(e)}

    async def health_check(self) -> bool:
        """Check if PostgreSQL is healthy."""
        if not self._session_factory:
            return False
        try:
            async with self._session_factory() as session:
                await session.execute(select(1))
                return True
        except Exception:
            return False

    # Batch operations optimized for PostgreSQL

    async def store_batch(self, entries: List[StoredEntry]) -> int:
        """Store multiple entries in a single transaction."""
        if not self._session_factory:
            return 0

        try:
            async with self._session_factory() as session:
                for entry in entries:
                    model = self._to_model(entry)
                    await session.merge(model)
                await session.commit()
                return len(entries)
        except Exception as e:
            self.logger.error("postgres_store_batch_failed", error=str(e))
            return 0

    async def delete_batch(self, entry_ids: List[str]) -> int:
        """Delete multiple entries in a single transaction."""
        if not self._session_factory or not entry_ids:
            return 0

        try:
            async with self._session_factory() as session:
                result = await session.execute(
                    delete(MemoryEntryModel).where(
                        MemoryEntryModel.id.in_(entry_ids)
                    )
                )
                await session.commit()
                return result.rowcount
        except Exception as e:
            self.logger.error("postgres_delete_batch_failed", error=str(e))
            return 0

    # PostgreSQL-specific methods

    async def vacuum(self) -> bool:
        """Run VACUUM to reclaim storage."""
        if not self._engine:
            return False

        try:
            async with self._engine.begin() as conn:
                await conn.execute("VACUUM ANALYZE memory_entries")
            return True
        except Exception as e:
            self.logger.error("postgres_vacuum_failed", error=str(e))
            return False

    async def get_expired_entries(self, limit: int = 100) -> List[StoredEntry]:
        """Get entries that have expired."""
        if not self._session_factory:
            return []

        try:
            async with self._session_factory() as session:
                result = await session.execute(
                    select(MemoryEntryModel)
                    .where(
                        and_(
                            MemoryEntryModel.expires_at.isnot(None),
                            MemoryEntryModel.expires_at < datetime.utcnow()
                        )
                    )
                    .limit(limit)
                )
                models = result.scalars().all()
                return [self._from_model(m) for m in models]
        except Exception as e:
            self.logger.error("postgres_get_expired_failed", error=str(e))
            return []

    async def cleanup_expired(self) -> int:
        """Delete all expired entries."""
        if not self._session_factory:
            return 0

        try:
            async with self._session_factory() as session:
                result = await session.execute(
                    delete(MemoryEntryModel).where(
                        and_(
                            MemoryEntryModel.expires_at.isnot(None),
                            MemoryEntryModel.expires_at < datetime.utcnow()
                        )
                    )
                )
                await session.commit()
                return result.rowcount
        except Exception as e:
            self.logger.error("postgres_cleanup_expired_failed", error=str(e))
            return 0
