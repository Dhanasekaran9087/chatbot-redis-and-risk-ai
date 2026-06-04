"""
Agent pool for reusable agents.

Provides:
- Pool of pre-created agents for fast allocation
- Agent recycling and cleanup
- Pool size management
- Health monitoring
"""

import asyncio
from collections import defaultdict
from datetime import datetime
from typing import Any, Dict, List, Optional, Set
from uuid import UUID

from pydantic import BaseModel

from agentic.core.agent_factory import AgentSpecification, get_agent_factory
from agentic.core.types import AgentStatus
from agentic.observability.logger import AgenticLogger


class PoolConfig(BaseModel):
    """Configuration for agent pool."""

    min_size: int = 5
    max_size: int = 50
    idle_timeout_seconds: int = 300  # 5 minutes
    health_check_interval_seconds: int = 30
    auto_scale: bool = True
    scale_up_threshold: float = 0.8  # 80% utilization
    scale_down_threshold: float = 0.2  # 20% utilization


class PooledAgent(BaseModel):
    """Metadata for a pooled agent."""

    agent_id: UUID
    agent_type: str
    status: str  # 'available', 'in_use', 'unhealthy'
    created_at: datetime
    last_used_at: Optional[datetime] = None
    use_count: int = 0


class AgentPool:
    """
    Pool of reusable agents.

    Features:
    - Pre-create agents for fast allocation
    - Recycle agents after use
    - Health monitoring and cleanup
    - Auto-scaling based on demand
    """

    def __init__(
        self,
        agent_type: str,
        template_spec: AgentSpecification,
        config: Optional[PoolConfig] = None,
    ):
        self.agent_type = agent_type
        self.template_spec = template_spec
        self.config = config or PoolConfig()

        self.logger = AgenticLogger(__name__)
        self.factory = get_agent_factory()

        # Pool storage
        self._available: List[Any] = []  # Available agents
        self._in_use: Dict[UUID, Any] = {}  # Currently used agents
        self._metadata: Dict[UUID, PooledAgent] = {}  # Agent metadata

        # Pool state
        self._total_created = 0
        self._total_recycled = 0
        self._total_removed = 0

        # Background tasks
        self._health_check_task: Optional[asyncio.Task] = None
        self._auto_scale_task: Optional[asyncio.Task] = None
        self._running = False

        self._lock = asyncio.Lock()

    async def start(self) -> None:
        """Start the pool and pre-create minimum agents."""
        if self._running:
            return

        self._running = True

        # Pre-create minimum agents
        await self._scale_to_size(self.config.min_size)

        # Start background tasks
        self._health_check_task = asyncio.create_task(self._health_check_loop())

        if self.config.auto_scale:
            self._auto_scale_task = asyncio.create_task(self._auto_scale_loop())

        self.logger.info(
            "agent_pool_started",
            agent_type=self.agent_type,
            min_size=self.config.min_size,
            max_size=self.config.max_size,
        )

    async def stop(self) -> None:
        """Stop the pool and cleanup."""
        self._running = False

        # Cancel background tasks
        if self._health_check_task:
            self._health_check_task.cancel()
            try:
                await self._health_check_task
            except asyncio.CancelledError:
                pass

        if self._auto_scale_task:
            self._auto_scale_task.cancel()
            try:
                await self._auto_scale_task
            except asyncio.CancelledError:
                pass

        # Cleanup all agents
        await self._cleanup_all()

        self.logger.info("agent_pool_stopped", agent_type=self.agent_type)

    async def acquire(self, timeout: Optional[float] = None) -> Any:
        """
        Acquire an agent from the pool.

        Args:
            timeout: Optional timeout in seconds

        Returns:
            Agent instance

        Raises:
            asyncio.TimeoutError: If timeout expires
            Exception: If no agents available
        """
        start_time = asyncio.get_event_loop().time()

        while True:
            async with self._lock:
                # Try to get available agent
                if self._available:
                    agent = self._available.pop(0)
                    agent_id = agent.agent_id if hasattr(agent, 'agent_id') else None

                    if agent_id:
                        # Move to in_use
                        self._in_use[agent_id] = agent

                        # Update metadata
                        if agent_id in self._metadata:
                            meta = self._metadata[agent_id]
                            meta.status = 'in_use'
                            meta.last_used_at = datetime.utcnow()
                            meta.use_count += 1

                    self.logger.debug("agent_acquired", agent_id=agent_id)
                    return agent

                # No agents available, try to create more
                if len(self._metadata) < self.config.max_size:
                    agent = await self._create_agent()
                    agent_id = agent.agent_id if hasattr(agent, 'agent_id') else None

                    if agent_id:
                        self._in_use[agent_id] = agent

                        meta = PooledAgent(
                            agent_id=agent_id,
                            agent_type=self.agent_type,
                            status='in_use',
                            created_at=datetime.utcnow(),
                            last_used_at=datetime.utcnow(),
                            use_count=1,
                        )
                        self._metadata[agent_id] = meta

                    self.logger.debug("agent_created_and_acquired", agent_id=agent_id)
                    return agent

            # Check timeout
            if timeout:
                elapsed = asyncio.get_event_loop().time() - start_time
                if elapsed >= timeout:
                    raise asyncio.TimeoutError("Failed to acquire agent within timeout")

            # Wait a bit before retrying
            await asyncio.sleep(0.1)

    async def release(self, agent: Any, cleanup: bool = False) -> None:
        """
        Release an agent back to the pool.

        Args:
            agent: Agent to release
            cleanup: Whether to cleanup agent (don't return to pool)
        """
        agent_id = agent.agent_id if hasattr(agent, 'agent_id') else None

        if not agent_id:
            return

        async with self._lock:
            # Remove from in_use
            if agent_id in self._in_use:
                del self._in_use[agent_id]

            # Cleanup or return to pool
            if cleanup:
                await self._remove_agent(agent_id)
            else:
                # Reset agent state if possible
                await self._reset_agent(agent)

                # Return to pool
                self._available.append(agent)

                # Update metadata
                if agent_id in self._metadata:
                    self._metadata[agent_id].status = 'available'

                self._total_recycled += 1

        self.logger.debug(
            "agent_released",
            agent_id=agent_id,
            cleanup=cleanup,
        )

    async def _create_agent(self) -> Any:
        """Create a new agent for the pool."""
        try:
            # Clone the template spec
            spec = AgentSpecification(
                agent_type=self.template_spec.agent_type,
                capabilities=self.template_spec.capabilities.copy(),
                config=self.template_spec.config.copy(),
                spawn_permission=self.template_spec.spawn_permission,
                metadata={
                    **self.template_spec.metadata,
                    "pooled": True,
                },
            )

            agent = await self.factory.create_from_specification(spec)

            self._total_created += 1

            return agent

        except Exception as e:
            self.logger.error("agent_creation_failed", error=str(e))
            raise

    async def _reset_agent(self, agent: Any) -> None:
        """Reset agent state for reuse."""
        try:
            # Reset state if agent has reset method
            if hasattr(agent, 'reset'):
                await agent.reset()

            # Otherwise try to reset state attributes
            elif hasattr(agent, 'state'):
                if hasattr(agent.state, 'status'):
                    agent.state.status = AgentStatus.IDLE
                if hasattr(agent.state, 'error'):
                    agent.state.error = None

        except Exception as e:
            self.logger.warning("agent_reset_failed", error=str(e))

    async def _remove_agent(self, agent_id: UUID) -> None:
        """Remove agent from pool permanently."""
        if agent_id in self._metadata:
            del self._metadata[agent_id]

        self._total_removed += 1

    async def _scale_to_size(self, target_size: int) -> None:
        """Scale pool to target size."""
        current_size = len(self._metadata)

        if target_size > current_size:
            # Scale up
            to_create = min(target_size - current_size, self.config.max_size - current_size)

            for _ in range(to_create):
                try:
                    agent = await self._create_agent()
                    agent_id = agent.agent_id if hasattr(agent, 'agent_id') else None

                    if agent_id:
                        self._available.append(agent)

                        meta = PooledAgent(
                            agent_id=agent_id,
                            agent_type=self.agent_type,
                            status='available',
                            created_at=datetime.utcnow(),
                        )
                        self._metadata[agent_id] = meta

                except Exception as e:
                    self.logger.error("scale_up_failed", error=str(e))

        elif target_size < current_size:
            # Scale down
            to_remove = current_size - target_size

            # Remove available agents first
            removed = 0
            while removed < to_remove and self._available:
                agent = self._available.pop(0)
                agent_id = agent.agent_id if hasattr(agent, 'agent_id') else None

                if agent_id:
                    await self._remove_agent(agent_id)
                    removed += 1

    async def _health_check_loop(self) -> None:
        """Background task to check agent health."""
        while self._running:
            try:
                await asyncio.sleep(self.config.health_check_interval_seconds)

                async with self._lock:
                    # Check idle timeout
                    now = datetime.utcnow()
                    to_remove = []

                    for agent_id, meta in self._metadata.items():
                        if meta.status == 'available' and meta.last_used_at:
                            idle_seconds = (now - meta.last_used_at).total_seconds()

                            if idle_seconds > self.config.idle_timeout_seconds:
                                to_remove.append(agent_id)

                    # Remove idle agents
                    for agent_id in to_remove:
                        # Find and remove from available
                        self._available = [
                            a for a in self._available
                            if not (hasattr(a, 'agent_id') and a.agent_id == agent_id)
                        ]

                        await self._remove_agent(agent_id)

                        self.logger.debug("idle_agent_removed", agent_id=agent_id)

            except asyncio.CancelledError:
                break
            except Exception as e:
                self.logger.error("health_check_failed", error=str(e))

    async def _auto_scale_loop(self) -> None:
        """Background task for auto-scaling."""
        while self._running:
            try:
                await asyncio.sleep(30)  # Check every 30 seconds

                async with self._lock:
                    total_agents = len(self._metadata)
                    available_count = len(self._available)
                    in_use_count = len(self._in_use)

                    if total_agents == 0:
                        continue

                    utilization = in_use_count / total_agents

                    # Scale up if high utilization
                    if utilization >= self.config.scale_up_threshold:
                        if total_agents < self.config.max_size:
                            # Create 25% more agents (at least 1)
                            to_create = max(1, int(total_agents * 0.25))
                            target_size = min(
                                total_agents + to_create,
                                self.config.max_size
                            )

                            await self._scale_to_size(target_size)

                            self.logger.info(
                                "pool_scaled_up",
                                utilization=utilization,
                                new_size=len(self._metadata),
                            )

                    # Scale down if low utilization
                    elif utilization <= self.config.scale_down_threshold:
                        if total_agents > self.config.min_size:
                            # Remove 25% of agents (at least keep min_size)
                            to_remove = max(1, int(total_agents * 0.25))
                            target_size = max(
                                total_agents - to_remove,
                                self.config.min_size
                            )

                            await self._scale_to_size(target_size)

                            self.logger.info(
                                "pool_scaled_down",
                                utilization=utilization,
                                new_size=len(self._metadata),
                            )

            except asyncio.CancelledError:
                break
            except Exception as e:
                self.logger.error("auto_scale_failed", error=str(e))

    async def _cleanup_all(self) -> None:
        """Cleanup all agents in the pool."""
        async with self._lock:
            # Clear all
            self._available.clear()
            self._in_use.clear()
            self._metadata.clear()

    def get_statistics(self) -> Dict[str, Any]:
        """Get pool statistics."""
        return {
            "agent_type": self.agent_type,
            "total_agents": len(self._metadata),
            "available": len(self._available),
            "in_use": len(self._in_use),
            "utilization": len(self._in_use) / len(self._metadata) if self._metadata else 0,
            "total_created": self._total_created,
            "total_recycled": self._total_recycled,
            "total_removed": self._total_removed,
            "config": {
                "min_size": self.config.min_size,
                "max_size": self.config.max_size,
                "auto_scale": self.config.auto_scale,
            },
        }


class AgentPoolManager:
    """Manages multiple agent pools."""

    def __init__(self):
        self.logger = AgenticLogger(__name__)
        self._pools: Dict[str, AgentPool] = {}
        self._lock = asyncio.Lock()

    async def create_pool(
        self,
        pool_name: str,
        agent_type: str,
        template_spec: AgentSpecification,
        config: Optional[PoolConfig] = None,
    ) -> AgentPool:
        """
        Create a new agent pool.

        Args:
            pool_name: Unique pool name
            agent_type: Type of agents in pool
            template_spec: Template for creating agents
            config: Optional pool configuration

        Returns:
            Created agent pool
        """
        async with self._lock:
            if pool_name in self._pools:
                raise ValueError(f"Pool '{pool_name}' already exists")

            pool = AgentPool(agent_type, template_spec, config)
            await pool.start()

            self._pools[pool_name] = pool

            self.logger.info("pool_created", pool_name=pool_name, agent_type=agent_type)

            return pool

    async def remove_pool(self, pool_name: str) -> bool:
        """
        Remove an agent pool.

        Args:
            pool_name: Pool name

        Returns:
            True if removed, False if not found
        """
        async with self._lock:
            if pool_name not in self._pools:
                return False

            pool = self._pools[pool_name]
            await pool.stop()

            del self._pools[pool_name]

            self.logger.info("pool_removed", pool_name=pool_name)

            return True

    def get_pool(self, pool_name: str) -> Optional[AgentPool]:
        """Get a pool by name."""
        return self._pools.get(pool_name)

    def list_pools(self) -> List[str]:
        """List all pool names."""
        return list(self._pools.keys())

    async def stop_all(self) -> None:
        """Stop all pools."""
        for pool in self._pools.values():
            await pool.stop()

        self._pools.clear()

    def get_statistics(self) -> Dict[str, Any]:
        """Get statistics for all pools."""
        return {
            "total_pools": len(self._pools),
            "pools": {
                name: pool.get_statistics()
                for name, pool in self._pools.items()
            },
        }


# Global pool manager instance
_global_pool_manager: Optional[AgentPoolManager] = None


def get_pool_manager() -> AgentPoolManager:
    """Get the global pool manager instance."""
    global _global_pool_manager
    if _global_pool_manager is None:
        _global_pool_manager = AgentPoolManager()
    return _global_pool_manager
