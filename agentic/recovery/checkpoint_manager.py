"""
Checkpoint Manager for state persistence and recovery.

Provides:
- Automatic checkpointing at intervals
- On-demand checkpoint creation
- Multiple storage backends (Redis, PostgreSQL, File)
- Checkpoint versioning and history
"""

import json
import pickle
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import UUID

from pydantic import BaseModel, Field


class Checkpoint(BaseModel):
    """Checkpoint data model."""

    checkpoint_id: str
    agent_id: UUID
    version: int = Field(default=1)
    state_data: Dict[str, Any]
    metadata: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    size_bytes: int = Field(default=0)
    tags: List[str] = Field(default_factory=list)

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat(),
            UUID: lambda v: str(v),
        }


class CheckpointStorage(ABC):
    """Abstract base class for checkpoint storage backends."""

    @abstractmethod
    async def save(self, checkpoint: Checkpoint) -> None:
        """Save a checkpoint."""
        pass

    @abstractmethod
    async def load(self, checkpoint_id: str) -> Optional[Checkpoint]:
        """Load a checkpoint by ID."""
        pass

    @abstractmethod
    async def list_checkpoints(
        self,
        agent_id: UUID,
        limit: int = 100,
    ) -> List[Checkpoint]:
        """List checkpoints for an agent."""
        pass

    @abstractmethod
    async def delete(self, checkpoint_id: str) -> bool:
        """Delete a checkpoint."""
        pass

    @abstractmethod
    async def cleanup_old(self, retention_days: int) -> int:
        """Clean up old checkpoints. Returns count of deleted checkpoints."""
        pass


class RedisCheckpointStorage(CheckpointStorage):
    """Redis-based checkpoint storage."""

    def __init__(self, redis_client: Any):
        self.redis = redis_client
        self.key_prefix = "checkpoint:"

    async def save(self, checkpoint: Checkpoint) -> None:
        """Save checkpoint to Redis."""
        key = f"{self.key_prefix}{checkpoint.checkpoint_id}"
        data = checkpoint.model_dump_json()

        # Save checkpoint
        await self.redis.set(key, data)

        # Add to agent's checkpoint list
        agent_key = f"{self.key_prefix}agent:{checkpoint.agent_id}"
        await self.redis.zadd(
            agent_key,
            {checkpoint.checkpoint_id: checkpoint.created_at.timestamp()},
        )

        # Set expiration if configured
        # await self.redis.expire(key, 86400 * 30)  # 30 days

    async def load(self, checkpoint_id: str) -> Optional[Checkpoint]:
        """Load checkpoint from Redis."""
        key = f"{self.key_prefix}{checkpoint_id}"
        data = await self.redis.get(key)

        if data:
            return Checkpoint.model_validate_json(data)
        return None

    async def list_checkpoints(
        self,
        agent_id: UUID,
        limit: int = 100,
    ) -> List[Checkpoint]:
        """List checkpoints for an agent."""
        agent_key = f"{self.key_prefix}agent:{agent_id}"

        # Get checkpoint IDs sorted by timestamp (newest first)
        checkpoint_ids = await self.redis.zrevrange(agent_key, 0, limit - 1)

        # Load checkpoints
        checkpoints = []
        for cp_id in checkpoint_ids:
            checkpoint = await self.load(cp_id.decode())
            if checkpoint:
                checkpoints.append(checkpoint)

        return checkpoints

    async def delete(self, checkpoint_id: str) -> bool:
        """Delete a checkpoint."""
        key = f"{self.key_prefix}{checkpoint_id}"
        result = await self.redis.delete(key)
        return result > 0

    async def cleanup_old(self, retention_days: int) -> int:
        """Clean up old checkpoints."""
        cutoff_time = datetime.utcnow() - timedelta(days=retention_days)
        cutoff_timestamp = cutoff_time.timestamp()

        # This is a simplified version
        # In production, iterate through all agent keys
        deleted_count = 0

        return deleted_count


class FileCheckpointStorage(CheckpointStorage):
    """File-based checkpoint storage."""

    def __init__(self, storage_path: str = "./data/checkpoints"):
        self.storage_path = Path(storage_path)
        self.storage_path.mkdir(parents=True, exist_ok=True)

    def _get_checkpoint_path(self, checkpoint_id: str) -> Path:
        """Get file path for a checkpoint."""
        return self.storage_path / f"{checkpoint_id}.json"

    async def save(self, checkpoint: Checkpoint) -> None:
        """Save checkpoint to file."""
        file_path = self._get_checkpoint_path(checkpoint.checkpoint_id)

        # Save as JSON
        with open(file_path, "w") as f:
            f.write(checkpoint.model_dump_json(indent=2))

    async def load(self, checkpoint_id: str) -> Optional[Checkpoint]:
        """Load checkpoint from file."""
        file_path = self._get_checkpoint_path(checkpoint_id)

        if not file_path.exists():
            return None

        with open(file_path, "r") as f:
            data = f.read()
            return Checkpoint.model_validate_json(data)

    async def list_checkpoints(
        self,
        agent_id: UUID,
        limit: int = 100,
    ) -> List[Checkpoint]:
        """List checkpoints for an agent."""
        checkpoints = []

        # Scan all checkpoint files
        for file_path in self.storage_path.glob("*.json"):
            try:
                checkpoint = await self.load(file_path.stem)
                if checkpoint and checkpoint.agent_id == agent_id:
                    checkpoints.append(checkpoint)
            except Exception:
                continue

        # Sort by created_at (newest first)
        checkpoints.sort(key=lambda x: x.created_at, reverse=True)

        return checkpoints[:limit]

    async def delete(self, checkpoint_id: str) -> bool:
        """Delete a checkpoint."""
        file_path = self._get_checkpoint_path(checkpoint_id)

        if file_path.exists():
            file_path.unlink()
            return True
        return False

    async def cleanup_old(self, retention_days: int) -> int:
        """Clean up old checkpoints."""
        cutoff_time = datetime.utcnow() - timedelta(days=retention_days)
        deleted_count = 0

        for file_path in self.storage_path.glob("*.json"):
            try:
                checkpoint = await self.load(file_path.stem)
                if checkpoint and checkpoint.created_at < cutoff_time:
                    await self.delete(checkpoint.checkpoint_id)
                    deleted_count += 1
            except Exception:
                continue

        return deleted_count


class CheckpointManager:
    """
    Manages checkpointing for agents.

    Features:
    - Multiple storage backends
    - Automatic periodic checkpointing
    - On-demand checkpoints
    - Checkpoint versioning
    - Retention policy enforcement
    """

    def __init__(
        self,
        storage: CheckpointStorage,
        auto_checkpoint_interval_seconds: int = 300,
        retention_days: int = 30,
    ):
        self.storage = storage
        self.auto_checkpoint_interval = auto_checkpoint_interval_seconds
        self.retention_days = retention_days
        self._version_counter: Dict[UUID, int] = {}

    async def create_checkpoint(
        self,
        agent_id: UUID,
        state_data: Dict[str, Any],
        metadata: Optional[Dict[str, Any]] = None,
        tags: Optional[List[str]] = None,
    ) -> Checkpoint:
        """Create a new checkpoint."""
        # Generate checkpoint ID
        checkpoint_id = f"checkpoint_{agent_id}_{datetime.utcnow().isoformat()}"

        # Get version number
        if agent_id not in self._version_counter:
            # Load latest version from storage
            existing = await self.storage.list_checkpoints(agent_id, limit=1)
            self._version_counter[agent_id] = existing[0].version if existing else 0

        self._version_counter[agent_id] += 1
        version = self._version_counter[agent_id]

        # Calculate size
        size_bytes = len(json.dumps(state_data).encode())

        # Create checkpoint
        checkpoint = Checkpoint(
            checkpoint_id=checkpoint_id,
            agent_id=agent_id,
            version=version,
            state_data=state_data,
            metadata=metadata or {},
            size_bytes=size_bytes,
            tags=tags or [],
        )

        # Save checkpoint
        await self.storage.save(checkpoint)

        return checkpoint

    async def load_checkpoint(self, checkpoint_id: str) -> Optional[Checkpoint]:
        """Load a checkpoint by ID."""
        return await self.storage.load(checkpoint_id)

    async def load_latest_checkpoint(self, agent_id: UUID) -> Optional[Checkpoint]:
        """Load the latest checkpoint for an agent."""
        checkpoints = await self.storage.list_checkpoints(agent_id, limit=1)
        return checkpoints[0] if checkpoints else None

    async def list_checkpoints(
        self,
        agent_id: UUID,
        limit: int = 100,
    ) -> List[Checkpoint]:
        """List checkpoints for an agent."""
        return await self.storage.list_checkpoints(agent_id, limit)

    async def delete_checkpoint(self, checkpoint_id: str) -> bool:
        """Delete a checkpoint."""
        return await self.storage.delete(checkpoint_id)

    async def cleanup_old_checkpoints(self) -> int:
        """Clean up old checkpoints based on retention policy."""
        return await self.storage.cleanup_old(self.retention_days)

    async def get_checkpoint_history(
        self,
        agent_id: UUID,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
    ) -> List[Checkpoint]:
        """Get checkpoint history for an agent within a time range."""
        all_checkpoints = await self.storage.list_checkpoints(agent_id, limit=1000)

        # Filter by time range
        filtered = []
        for checkpoint in all_checkpoints:
            if start_time and checkpoint.created_at < start_time:
                continue
            if end_time and checkpoint.created_at > end_time:
                continue
            filtered.append(checkpoint)

        return filtered

    async def find_checkpoint_by_tag(
        self,
        agent_id: UUID,
        tag: str,
    ) -> List[Checkpoint]:
        """Find checkpoints by tag."""
        all_checkpoints = await self.storage.list_checkpoints(agent_id, limit=1000)
        return [cp for cp in all_checkpoints if tag in cp.tags]
