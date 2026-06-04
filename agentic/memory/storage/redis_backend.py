"""
Redis storage backend for fast, ephemeral memory storage.

Ideal for:
- Working memory (short-term context)
- Shared memory (cross-agent state)
- Cache layer for frequently accessed data
"""

import json
from datetime import datetime
from typing import Any, Dict, List, Optional

import redis.asyncio as redis

from agentic.memory.storage.base import StorageBackend, StorageConfig, StoredEntry
from agentic.observability.logger import AgenticLogger


class RedisBackend(StorageBackend):
    """
    Redis storage backend.

    Features:
    - Fast read/write operations
    - Automatic TTL support
    - Pub/sub for real-time updates
    - Clustering support
    - Atomic operations
    """

    def __init__(self, config: StorageConfig = None):
        super().__init__(config or StorageConfig())
        self.logger = AgenticLogger(__name__)
        self._client: Optional[redis.Redis] = None
        self._prefix = self.config.redis_prefix

    async def initialize(self) -> None:
        """Initialize Redis connection."""
        try:
            self._client = redis.from_url(
                self.config.redis_url,
                encoding="utf-8",
                decode_responses=True,
            )
            # Test connection
            await self._client.ping()
            self._initialized = True
            self.logger.info("redis_backend_initialized", url=self.config.redis_url)
        except Exception as e:
            self.logger.error("redis_backend_init_failed", error=str(e))
            raise

    async def shutdown(self) -> None:
        """Shutdown Redis connection."""
        if self._client:
            await self._client.close()
            self._client = None
        self._initialized = False
        self.logger.info("redis_backend_shutdown")

    def _key(self, entry_id: str) -> str:
        """Generate Redis key for an entry."""
        return f"{self._prefix}entry:{entry_id}"

    def _index_key(self, index_type: str, value: str) -> str:
        """Generate Redis key for an index."""
        return f"{self._prefix}index:{index_type}:{value}"

    def _serialize(self, entry: StoredEntry) -> str:
        """Serialize entry to JSON."""
        data = entry.model_dump()
        # Convert datetime to ISO format
        for field in ["created_at", "last_accessed", "expires_at"]:
            if data.get(field):
                if isinstance(data[field], datetime):
                    data[field] = data[field].isoformat()
        return json.dumps(data)

    def _deserialize(self, data: str) -> StoredEntry:
        """Deserialize JSON to entry."""
        parsed = json.loads(data)
        # Convert ISO strings back to datetime
        for field in ["created_at", "last_accessed", "expires_at"]:
            if parsed.get(field):
                parsed[field] = datetime.fromisoformat(parsed[field])
        return StoredEntry(**parsed)

    async def store(self, entry: StoredEntry) -> bool:
        """Store a memory entry in Redis."""
        if not self._client:
            return False

        try:
            key = self._key(entry.id)
            data = self._serialize(entry)
            
            # Store the entry
            if self.config.redis_ttl_seconds:
                await self._client.setex(key, self.config.redis_ttl_seconds, data)
            else:
                await self._client.set(key, data)

            # Update indexes
            await self._client.sadd(self._index_key("agent", entry.agent_id), entry.id)
            await self._client.sadd(self._index_key("type", entry.memory_type), entry.id)
            await self._client.sadd(f"{self._prefix}all_entries", entry.id)

            # Index tags
            for tag in entry.tags:
                await self._client.sadd(self._index_key("tag", tag), entry.id)

            return True
        except Exception as e:
            self.logger.error("redis_store_failed", error=str(e), entry_id=entry.id)
            return False

    async def retrieve(self, entry_id: str) -> Optional[StoredEntry]:
        """Retrieve a memory entry from Redis."""
        if not self._client:
            return None

        try:
            key = self._key(entry_id)
            data = await self._client.get(key)
            if data:
                return self._deserialize(data)
            return None
        except Exception as e:
            self.logger.error("redis_retrieve_failed", error=str(e), entry_id=entry_id)
            return None

    async def delete(self, entry_id: str) -> bool:
        """Delete a memory entry from Redis."""
        if not self._client:
            return False

        try:
            # Get entry first to clean up indexes
            entry = await self.retrieve(entry_id)
            if not entry:
                return False

            # Delete the entry
            key = self._key(entry_id)
            await self._client.delete(key)

            # Clean up indexes
            await self._client.srem(self._index_key("agent", entry.agent_id), entry_id)
            await self._client.srem(self._index_key("type", entry.memory_type), entry_id)
            await self._client.srem(f"{self._prefix}all_entries", entry_id)

            for tag in entry.tags:
                await self._client.srem(self._index_key("tag", tag), entry_id)

            return True
        except Exception as e:
            self.logger.error("redis_delete_failed", error=str(e), entry_id=entry_id)
            return False

    async def list_entries(
        self,
        agent_id: Optional[str] = None,
        memory_type: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[StoredEntry]:
        """List memory entries with optional filtering."""
        if not self._client:
            return []

        try:
            # Determine which index to use
            if agent_id and memory_type:
                # Intersection of both indexes
                agent_key = self._index_key("agent", agent_id)
                type_key = self._index_key("type", memory_type)
                entry_ids = await self._client.sinter(agent_key, type_key)
            elif agent_id:
                entry_ids = await self._client.smembers(self._index_key("agent", agent_id))
            elif memory_type:
                entry_ids = await self._client.smembers(self._index_key("type", memory_type))
            else:
                entry_ids = await self._client.smembers(f"{self._prefix}all_entries")

            # Retrieve entries
            entries = []
            for entry_id in list(entry_ids)[offset : offset + limit]:
                entry = await self.retrieve(entry_id)
                if entry:
                    entries.append(entry)
            # Sort by created_at descending
            entries.sort(key=lambda e: e.created_at, reverse=True)
            #lat cmd
            #     for entry_id in entry_ids:
        #         entry = await self.retrieve(entry_id)
        #         if entry:
        #             entries.append(entry)

        # # ✅ Step 2: Sort by created_at DESC (latest first)
        #     entries.sort(key=lambda e: e.created_at, reverse=True)
 
        # # ✅ Step 3: Apply pagination AFTER sorting
        #     entries = entries[offset: offset + limit]

        #     return entries

            #lat cmd
            return entries
        except Exception as e:
            self.logger.error("redis_list_failed", error=str(e))
            return []
    #old one
    # async def search(
    #     self,
    #     query: str,
    #     agent_id: Optional[str] = None,
    #     memory_type: Optional[str] = None,
    #     tags: Optional[List[str]] = None,
    #     metadata_filter: Optional[Dict[str, Any]] = None,
    #     min_relevance: float = 0.0,
    #     limit: int = 10,
    # ) -> List[StoredEntry]:
    #     """Search for memory entries."""
    #     if not self._client:
    #         return []

    #     try:
    #         # Start with all matching entries
    #         entries = await self.list_entries(
    #             agent_id=agent_id,
    #             memory_type=memory_type,
    #             limit=1000,  # Get more for filtering
    #         )
    #         print(f"Search candidates before filtering: {entries}")
    #         results = []
    #         query_lower = query.lower() if query else ""

    #         for entry in entries:
    #             # Filter by tags
    #             if tags:
    #                 if not any(tag in entry.tags for tag in tags):
    #                     continue

    #             # Filter by metadata
    #             if metadata_filter:
    #                 match = True
    #                 for key, value in metadata_filter.items():
    #                     if entry.metadata.get(key) != value:
    #                         match = False
    #                         break
    #                 if not match:
    #                     continue

    #             # Calculate relevance
    #             relevance = 0.0
    #             if query_lower:
    #                 content_lower = entry.content.lower()
    #                 if query_lower in content_lower:
    #                     relevance = 0.8
    #                 elif any(word in content_lower for word in query_lower.split()):
    #                     relevance = 0.5
    #                 else:
    #                     continue
    #             else:
    #                 relevance = entry.relevance_score

    #             if relevance < min_relevance:
    #                 continue

    #             result = entry.model_copy()
    #             result.relevance_score = relevance
    #             results.append(result)

    #         # Sort by relevance
    #         results.sort(key=lambda e: e.relevance_score, reverse=True)

    #         return results[:limit]
    #     except Exception as e:
    #         self.logger.error("redis_search_failed", error=str(e))
    #         return []
    async def search(
        self,
        query: str,
        agent_id: Optional[str] = None,
        memory_type: Optional[str] = None,
        tags: Optional[List[str]] = None,
        metadata_filter: Optional[Dict[str, Any]] = None,
        min_relevance: float = 0.4,
        limit: int = 10,
    ) -> List[StoredEntry]:
        """Search for memory entries with improved relevance scoring."""
        
        if not self._client:
            return []

        try:
            # Stop words to ignore
            STOP_WORDS = {
                "how","is","the","in","it","a","an","what","why","when","where",
                "are","was","were","be","to","of","and","for","on","at","this"
            }

            # Get candidate entries
            entries = await self.list_entries(
                agent_id=agent_id,
                memory_type=memory_type,
                limit=1000
            )

            results = []

            # Clean query words
            query_words = [
                w.lower()
                for w in query.split()
                if w.lower() not in STOP_WORDS and len(w) > 2
            ]

            for entry in entries:

                # Tag filtering
                if tags and not any(tag in entry.tags for tag in tags):
                    continue

                # Metadata filtering
                if metadata_filter:
                    if any(entry.metadata.get(k) != v for k, v in metadata_filter.items()):
                        continue

                content = entry.content.lower()

                # Count matching keywords
                match_count = sum(1 for word in query_words if word in content)

                if match_count == 0:
                    continue

                # Calculate relevance score
                relevance = match_count / len(query_words)

                if relevance < min_relevance:
                    continue

                result = entry.model_copy()
                result.relevance_score = relevance
                results.append(result)

            # Sort best match first
            results.sort(key=lambda e: e.relevance_score, reverse=True)

            return results[:limit]

        except Exception as e:
            self.logger.error("redis_search_failed", error=str(e))
            return []
    async def count(
        self,
        agent_id: Optional[str] = None,
        memory_type: Optional[str] = None,
    ) -> int:
        """Count entries matching criteria."""
        if not self._client:
            return 0

        try:
            if agent_id and memory_type:
                agent_key = self._index_key("agent", agent_id)
                type_key = self._index_key("type", memory_type)
                return await self._client.sintercard(2, [agent_key, type_key])
            elif agent_id:
                return await self._client.scard(self._index_key("agent", agent_id))
            elif memory_type:
                return await self._client.scard(self._index_key("type", memory_type))
            else:
                return await self._client.scard(f"{self._prefix}all_entries")
        except Exception as e:
            self.logger.error("redis_count_failed", error=str(e))
            return 0

    async def clear(
        self,
        agent_id: Optional[str] = None,
        memory_type: Optional[str] = None,
    ) -> int:
        """Clear entries matching criteria."""
        if not self._client:
            return 0

        try:
            entries = await self.list_entries(
                agent_id=agent_id,
                memory_type=memory_type,
                limit=10000,
            )

            count = 0
            for entry in entries:
                if await self.delete(entry.id):
                    count += 1

            return count
        except Exception as e:
            self.logger.error("redis_clear_failed", error=str(e))
            return 0

    async def update_access(self, entry_id: str) -> bool:
        """Update access statistics for an entry."""
        if not self._client:
            return False

        try:
            entry = await self.retrieve(entry_id)
            if entry:
                entry.access_count += 1
                entry.last_accessed = datetime.utcnow()
                return await self.store(entry)
            return False
        except Exception as e:
            self.logger.error("redis_update_access_failed", error=str(e))
            return False

    async def get_statistics(self) -> Dict[str, Any]:
        """Get storage statistics."""
        if not self._client:
            return {"backend": "redis", "initialized": False}

        try:
            total = await self._client.scard(f"{self._prefix}all_entries")

            # Get Redis info
            info = await self._client.info("memory")

            return {
                "backend": "redis",
                "total_entries": total,
                "used_memory": info.get("used_memory_human", "unknown"),
                "connected": True,
                "initialized": self._initialized,
            }
        except Exception as e:
            self.logger.error("redis_stats_failed", error=str(e))
            return {"backend": "redis", "initialized": False, "error": str(e)}

    async def health_check(self) -> bool:
        """Check if Redis is healthy."""
        if not self._client:
            return False
        try:
            await self._client.ping()
            return True
        except Exception:
            return False

    # Redis-specific methods

    async def publish(self, channel: str, message: str) -> int:
        """Publish a message to a Redis channel."""
        if not self._client:
            return 0
        return await self._client.publish(f"{self._prefix}channel:{channel}", message)

    async def subscribe(self, channel: str):
        """Subscribe to a Redis channel."""
        if not self._client:
            return None
        pubsub = self._client.pubsub()
        await pubsub.subscribe(f"{self._prefix}channel:{channel}")
        return pubsub

    async def set_with_ttl(self, entry: StoredEntry, ttl_seconds: int) -> bool:
        """Store an entry with a specific TTL."""
        if not self._client:
            return False

        try:
            key = self._key(entry.id)
            data = self._serialize(entry)
            await self._client.setex(key, ttl_seconds, data)

            # Update indexes (they don't have TTL, cleaned up on access)
            await self._client.sadd(self._index_key("agent", entry.agent_id), entry.id)
            await self._client.sadd(self._index_key("type", entry.memory_type), entry.id)
            await self._client.sadd(f"{self._prefix}all_entries", entry.id)

            return True
        except Exception as e:
            self.logger.error("redis_set_ttl_failed", error=str(e))
            return False
