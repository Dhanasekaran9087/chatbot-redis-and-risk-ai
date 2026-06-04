"""
Agent lifecycle management system.

Provides:
- Dynamic agent creation and termination
- Parent-child relationship tracking
- Resource management and limits
- TTL (time-to-live) support
- Cascade termination policies
- Orphan handling
"""

import asyncio
from collections import defaultdict
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Set
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from agentic.core.types import AgentStatus
from agentic.observability.logger import AgenticLogger
from agentic.observability.metrics import get_metrics


class CascadePolicy(str, Enum):
    """Policy for handling children when parent terminates."""

    CASCADE_ALL = "cascade_all"  # Terminate all children recursively
    CASCADE_NONE = "cascade_none"  # Leave children running (orphan)
    ORPHAN_ADOPT = "orphan_adopt"  # Re-assign to grandparent or system


class SpawnPermission(str, Enum):
    """Permission levels for spawning agents."""

    NONE = "none"  # Cannot spawn
    LIMITED = "limited"  # Can spawn with restrictions
    UNLIMITED = "unlimited"  # No restrictions


class AgentRelationship(BaseModel):
    """Represents parent-child relationship."""

    parent_id: UUID
    child_id: UUID
    created_at: datetime = Field(default_factory=datetime.utcnow)
    cascade_policy: CascadePolicy = CascadePolicy.CASCADE_ALL


class AgentLifecycleInfo(BaseModel):
    """Lifecycle information for an agent."""

    agent_id: UUID
    agent_type: str
    status: AgentStatus
    parent_id: Optional[UUID] = None
    children_ids: Set[UUID] = Field(default_factory=set)
    created_at: datetime = Field(default_factory=datetime.utcnow)
    terminated_at: Optional[datetime] = None
    ttl_seconds: Optional[int] = None
    expires_at: Optional[datetime] = None
    spawn_permission: SpawnPermission = SpawnPermission.LIMITED
    spawn_count: int = 0  # Number of children spawned
    depth: int = 0  # Depth in family tree
    metadata: Dict[str, Any] = Field(default_factory=dict)


class ResourceLimits(BaseModel):
    """Resource limits for agent creation."""

    max_total_agents: int = 1000
    max_agents_per_parent: int = 50
    max_family_depth: int = 5
    max_spawn_rate_per_minute: int = 100
    default_ttl_seconds: Optional[int] = None


class LifecycleManagerError(Exception):
    """Base exception for lifecycle manager errors."""

    pass


class ResourceLimitExceeded(LifecycleManagerError):
    """Raised when resource limits are exceeded."""

    pass


class PermissionDenied(LifecycleManagerError):
    """Raised when agent lacks permission."""

    pass


class CircularDependencyError(LifecycleManagerError):
    """Raised when circular dependency detected."""

    pass


class AgentLifecycleManager:
    """
    Manages agent lifecycle, relationships, and resources.

    Features:
    - Parent-child relationship tracking
    - Resource limits and safety checks
    - TTL support for temporary agents
    - Cascade termination
    - Orphan handling
    - Rate limiting
    """

    def __init__(
        self,
        limits: Optional[ResourceLimits] = None,
        ttl_check_interval: float = 5.0,
    ):
        self.logger = AgenticLogger(__name__)
        self.metrics = get_metrics()

        self.limits = limits or ResourceLimits()
        self.ttl_check_interval = ttl_check_interval

        # Agent tracking
        self._agents: Dict[UUID, AgentLifecycleInfo] = {}
        self._relationships: Dict[UUID, List[AgentRelationship]] = defaultdict(list)

        # Reverse lookup for finding parents
        self._parent_lookup: Dict[UUID, UUID] = {}

        # Spawn rate tracking (agent_id -> timestamps)
        self._spawn_timestamps: Dict[UUID, List[datetime]] = defaultdict(list)

        # TTL monitoring
        self._ttl_check_task: Optional[asyncio.Task] = None
        self._running = False

        self._lock = asyncio.Lock()

    async def start(self) -> None:
        """Start the lifecycle manager."""
        if self._running:
            return

        self._running = True
        self._ttl_check_task = asyncio.create_task(self._ttl_monitor())

        self.logger.info("lifecycle_manager_started")

    async def stop(self) -> None:
        """Stop the lifecycle manager."""
        self._running = False

        if self._ttl_check_task:
            self._ttl_check_task.cancel()
            try:
                await self._ttl_check_task
            except asyncio.CancelledError:
                pass

        self.logger.info("lifecycle_manager_stopped")

    async def register_agent(
        self,
        agent_id: UUID,
        agent_type: str,
        parent_id: Optional[UUID] = None,
        ttl_seconds: Optional[int] = None,
        spawn_permission: SpawnPermission = SpawnPermission.LIMITED,
        cascade_policy: CascadePolicy = CascadePolicy.CASCADE_ALL,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Register an agent with the lifecycle manager.

        Args:
            agent_id: Agent ID
            agent_type: Type of agent
            parent_id: Optional parent agent ID
            ttl_seconds: Time to live in seconds
            spawn_permission: Permission level for spawning
            cascade_policy: Policy for children when this agent terminates
            metadata: Optional metadata

        Raises:
            ResourceLimitExceeded: If limits exceeded
            CircularDependencyError: If circular dependency detected
        """
        async with self._lock:
            # Check if already registered
            if agent_id in self._agents:
                raise LifecycleManagerError(f"Agent {agent_id} already registered")

            # Check total agent limit
            if len(self._agents) >= self.limits.max_total_agents:
                raise ResourceLimitExceeded(
                    f"Maximum total agents ({self.limits.max_total_agents}) exceeded"
                )

            depth = 0

            # Handle parent relationship
            if parent_id:
                # Check parent exists
                if parent_id not in self._agents:
                    raise LifecycleManagerError(f"Parent agent {parent_id} not found")

                parent_info = self._agents[parent_id]

                # Check parent's child limit
                if len(parent_info.children_ids) >= self.limits.max_agents_per_parent:
                    raise ResourceLimitExceeded(
                        f"Parent {parent_id} has reached max children limit ({self.limits.max_agents_per_parent})"
                    )

                # Calculate depth
                depth = parent_info.depth + 1

                # Check depth limit
                if depth > self.limits.max_family_depth:
                    raise ResourceLimitExceeded(
                        f"Maximum family depth ({self.limits.max_family_depth}) exceeded"
                    )

                # Check for circular dependencies
                if self._would_create_cycle(agent_id, parent_id):
                    raise CircularDependencyError(
                        f"Creating agent {agent_id} under {parent_id} would create circular dependency"
                    )

                # Create relationship
                relationship = AgentRelationship(
                    parent_id=parent_id,
                    child_id=agent_id,
                    cascade_policy=cascade_policy,
                )

                self._relationships[parent_id].append(relationship)
                self._parent_lookup[agent_id] = parent_id

                # Update parent's children
                parent_info.children_ids.add(agent_id)
                parent_info.spawn_count += 1

            # Calculate expiration
            expires_at = None
            if ttl_seconds is not None:
                expires_at = datetime.utcnow() + timedelta(seconds=ttl_seconds)
            elif self.limits.default_ttl_seconds:
                ttl_seconds = self.limits.default_ttl_seconds
                expires_at = datetime.utcnow() + timedelta(seconds=ttl_seconds)

            # Create lifecycle info
            info = AgentLifecycleInfo(
                agent_id=agent_id,
                agent_type=agent_type,
                status=AgentStatus.INITIALIZING,
                parent_id=parent_id,
                ttl_seconds=ttl_seconds,
                expires_at=expires_at,
                spawn_permission=spawn_permission,
                depth=depth,
                metadata=metadata or {},
            )

            self._agents[agent_id] = info

            self.metrics.record_agent_lifecycle_event(
                event="agent_registered",
                agent_id=str(agent_id),
                agent_type=agent_type,
            )

            self.logger.info(
                "agent_registered",
                agent_id=agent_id,
                agent_type=agent_type,
                parent_id=parent_id,
                depth=depth,
                ttl_seconds=ttl_seconds,
            )

    def _unregister_agent_unlocked(
        self,
        agent_id: UUID,
        cascade: bool = True,
    ) -> List[UUID]:
        """
        Internal method to unregister an agent without acquiring the lock.
        Must be called while holding self._lock.

        Args:
            agent_id: Agent ID to unregister
            cascade: Whether to apply cascade policy

        Returns:
            List of terminated agent IDs

        Raises:
            LifecycleManagerError: If agent not found
        """
        if agent_id not in self._agents:
            raise LifecycleManagerError(f"Agent {agent_id} not found")

        terminated_ids = []

        # Get agent info
        info = self._agents[agent_id]

        # Handle children based on cascade policy
        cascade_policy = CascadePolicy.CASCADE_NONE
        if cascade and info.children_ids:
            # Get cascade policy from the relationship where this agent is the parent
            # Check the relationships this agent has with its children
            agent_rels = self._relationships.get(agent_id, [])
            if agent_rels:
                # Use the cascade policy from the first child relationship
                # (typically all children use the same policy)
                cascade_policy = agent_rels[0].cascade_policy
            else:
                # Fallback: check if there's a policy defined when this agent was created
                # by looking at the relationship where this agent is the child
                if info.parent_id:
                    parent_rels = self._relationships.get(info.parent_id, [])
                    for rel in parent_rels:
                        if rel.child_id == agent_id:
                            cascade_policy = rel.cascade_policy
                            break
                else:
                    # Default to CASCADE_ALL for root agents with children
                    cascade_policy = CascadePolicy.CASCADE_ALL

            if cascade_policy == CascadePolicy.CASCADE_ALL:
                # Terminate all children recursively
                for child_id in list(info.children_ids):
                    child_terminated = self._unregister_agent_unlocked(
                        child_id, cascade=True
                    )
                    terminated_ids.extend(child_terminated)

            elif cascade_policy == CascadePolicy.ORPHAN_ADOPT:
                # Re-assign children to grandparent
                grandparent_id = info.parent_id

                for child_id in list(info.children_ids):
                    if grandparent_id:
                        # Adopt by grandparent
                        self._reparent_agent_unlocked(child_id, grandparent_id)
                    else:
                        # Orphan at root level
                        self._reparent_agent_unlocked(child_id, None)

            # CASCADE_NONE: Leave children as orphans (do nothing)

        # Remove from parent's children
        if info.parent_id and info.parent_id in self._agents:
            parent_info = self._agents[info.parent_id]
            parent_info.children_ids.discard(agent_id)

        # Remove relationships
        if agent_id in self._relationships:
            del self._relationships[agent_id]

        # Remove from parent lookup
        if agent_id in self._parent_lookup:
            del self._parent_lookup[agent_id]

        # Update info
        info.status = AgentStatus.TERMINATED
        info.terminated_at = datetime.utcnow()

        # Remove from agents (keep a record briefly for debugging)
        del self._agents[agent_id]

        terminated_ids.append(agent_id)

        self.metrics.record_agent_lifecycle_event(
            event="agent_unregistered",
            agent_id=str(agent_id),
            agent_type=info.agent_type,
        )

        self.logger.info(
            "agent_unregistered",
            agent_id=agent_id,
            cascade_policy=cascade_policy.value if cascade else "none",
            children_terminated=len(terminated_ids) - 1,
        )

        return terminated_ids

    async def unregister_agent(
        self,
        agent_id: UUID,
        cascade: bool = True,
    ) -> List[UUID]:
        """
        Unregister an agent and optionally cascade to children.

        Args:
            agent_id: Agent ID to unregister
            cascade: Whether to apply cascade policy

        Returns:
            List of terminated agent IDs

        Raises:
            LifecycleManagerError: If agent not found
        """
        async with self._lock:
            return self._unregister_agent_unlocked(agent_id, cascade)

    async def check_spawn_permission(
        self,
        parent_id: UUID,
        count: int = 1,
    ) -> tuple[bool, Optional[str]]:
        """
        Check if agent can spawn children.

        Args:
            parent_id: Parent agent ID
            count: Number of children to spawn

        Returns:
            Tuple of (allowed, reason_if_denied)
        """
        if parent_id not in self._agents:
            return False, f"Agent {parent_id} not found"

        parent_info = self._agents[parent_id]

        # Check spawn permission
        if parent_info.spawn_permission == SpawnPermission.NONE:
            return False, "Agent has no spawn permission"

        # Check if parent is terminated
        if parent_info.status == AgentStatus.TERMINATED:
            return False, "Parent agent is terminated"

        # Check total agents limit
        if len(self._agents) + count > self.limits.max_total_agents:
            return False, f"Would exceed max total agents ({self.limits.max_total_agents})"

        # Check parent's child limit
        if len(parent_info.children_ids) + count > self.limits.max_agents_per_parent:
            return (
                False,
                f"Would exceed max children per parent ({self.limits.max_agents_per_parent})",
            )

        # Check depth limit
        if parent_info.depth + 1 > self.limits.max_family_depth:
            return False, f"Would exceed max depth ({self.limits.max_family_depth})"

        # Check spawn rate limiting (for LIMITED permission)
        if parent_info.spawn_permission == SpawnPermission.LIMITED:
            if not await self._check_spawn_rate(parent_id, count):
                return False, "Spawn rate limit exceeded"

        return True, None

    async def _check_spawn_rate(self, agent_id: UUID, count: int) -> bool:
        """Check if agent is within spawn rate limit."""
        now = datetime.utcnow()
        cutoff = now - timedelta(minutes=1)

        # Clean old timestamps
        self._spawn_timestamps[agent_id] = [
            ts for ts in self._spawn_timestamps[agent_id] if ts > cutoff
        ]

        # Check if adding new spawns would exceed limit
        if (
            len(self._spawn_timestamps[agent_id]) + count
            > self.limits.max_spawn_rate_per_minute
        ):
            return False

        # Record spawns
        for _ in range(count):
            self._spawn_timestamps[agent_id].append(now)

        return True

    def _would_create_cycle(self, new_agent_id: UUID, parent_id: UUID) -> bool:
        """Check if adding agent would create circular dependency."""
        # Walk up the parent chain
        current = parent_id
        visited = {new_agent_id}

        while current:
            if current in visited:
                return True  # Cycle detected

            visited.add(current)
            current = self._parent_lookup.get(current)

        return False

    def _reparent_agent_unlocked(
        self,
        agent_id: UUID,
        new_parent_id: Optional[UUID],
    ) -> None:
        """
        Internal method to change agent's parent without acquiring the lock.
        Must be called while holding self._lock.
        """
        if agent_id not in self._agents:
            return

        info = self._agents[agent_id]
        old_parent_id = info.parent_id

        # Remove from old parent
        if old_parent_id and old_parent_id in self._agents:
            old_parent = self._agents[old_parent_id]
            old_parent.children_ids.discard(agent_id)

            # Remove old relationship
            old_rels = self._relationships.get(old_parent_id, [])
            self._relationships[old_parent_id] = [
                r for r in old_rels if r.child_id != agent_id
            ]

        # Add to new parent
        info.parent_id = new_parent_id

        if new_parent_id:
            if new_parent_id in self._agents:
                new_parent = self._agents[new_parent_id]
                new_parent.children_ids.add(agent_id)

                # Create new relationship
                relationship = AgentRelationship(
                    parent_id=new_parent_id,
                    child_id=agent_id,
                )
                self._relationships[new_parent_id].append(relationship)

                self._parent_lookup[agent_id] = new_parent_id

                # Update depth
                info.depth = new_parent.depth + 1
            else:
                self.logger.warning(
                    "new_parent_not_found",
                    agent_id=agent_id,
                    new_parent_id=new_parent_id,
                )
        else:
            # Orphaned at root level
            if agent_id in self._parent_lookup:
                del self._parent_lookup[agent_id]
            info.depth = 0

        self.logger.info(
            "agent_reparented",
            agent_id=agent_id,
            old_parent_id=old_parent_id,
            new_parent_id=new_parent_id,
        )

    async def _reparent_agent(
        self,
        agent_id: UUID,
        new_parent_id: Optional[UUID],
    ) -> None:
        """Change agent's parent (for orphan adoption)."""
        async with self._lock:
            self._reparent_agent_unlocked(agent_id, new_parent_id)

    async def _ttl_monitor(self) -> None:
        """Background task to monitor TTL and terminate expired agents."""
        while self._running:
            try:
                await asyncio.sleep(self.ttl_check_interval)

                now = datetime.utcnow()
                expired = []

                # Find expired agents
                for agent_id, info in self._agents.items():
                    if info.expires_at and info.expires_at <= now:
                        if info.status != AgentStatus.TERMINATED:
                            expired.append(agent_id)

                # Terminate expired agents
                for agent_id in expired:
                    try:
                        await self.unregister_agent(agent_id, cascade=True)
                        self.logger.info("agent_ttl_expired", agent_id=agent_id)
                    except Exception as e:
                        self.logger.error(
                            "ttl_termination_failed",
                            agent_id=agent_id,
                            error=str(e),
                        )

            except asyncio.CancelledError:
                break
            except Exception as e:
                self.logger.error("ttl_monitor_error", error=str(e))

    def get_agent_info(self, agent_id: UUID) -> Optional[AgentLifecycleInfo]:
        """Get lifecycle info for an agent."""
        return self._agents.get(agent_id)

    def get_children(self, agent_id: UUID) -> List[UUID]:
        """Get all direct children of an agent."""
        info = self._agents.get(agent_id)
        return list(info.children_ids) if info else []

    def get_descendants(self, agent_id: UUID) -> List[UUID]:
        """Get all descendants (children, grandchildren, etc.) of an agent."""
        descendants = []

        def collect_descendants(aid: UUID):
            children = self.get_children(aid)
            descendants.extend(children)
            for child_id in children:
                collect_descendants(child_id)

        collect_descendants(agent_id)
        return descendants

    def get_ancestors(self, agent_id: UUID) -> List[UUID]:
        """Get all ancestors (parent, grandparent, etc.) of an agent."""
        ancestors = []
        current = agent_id

        while current in self._parent_lookup:
            parent = self._parent_lookup[current]
            ancestors.append(parent)
            current = parent

        return ancestors

    def get_family_tree(self, root_id: UUID) -> Dict[str, Any]:
        """Get complete family tree starting from root."""
        info = self._agents.get(root_id)
        if not info:
            return {}

        tree = {
            "agent_id": str(root_id),
            "agent_type": info.agent_type,
            "status": info.status.value,
            "depth": info.depth,
            "children": [],
        }

        for child_id in info.children_ids:
            child_tree = self.get_family_tree(child_id)
            if child_tree:
                tree["children"].append(child_tree)

        return tree

    def get_statistics(self) -> Dict[str, Any]:
        """Get lifecycle manager statistics."""
        total_agents = len(self._agents)

        by_status = defaultdict(int)
        by_type = defaultdict(int)
        by_depth = defaultdict(int)

        root_agents = 0
        agents_with_ttl = 0

        for info in self._agents.values():
            by_status[info.status.value] += 1
            by_type[info.agent_type] += 1
            by_depth[info.depth] += 1

            if not info.parent_id:
                root_agents += 1

            if info.ttl_seconds:
                agents_with_ttl += 1

        return {
            "total_agents": total_agents,
            "root_agents": root_agents,
            "agents_with_ttl": agents_with_ttl,
            "by_status": dict(by_status),
            "by_type": dict(by_type),
            "by_depth": dict(by_depth),
            "limits": {
                "max_total_agents": self.limits.max_total_agents,
                "max_agents_per_parent": self.limits.max_agents_per_parent,
                "max_family_depth": self.limits.max_family_depth,
            },
        }


# Global lifecycle manager instance
_global_lifecycle_manager: Optional[AgentLifecycleManager] = None


def get_lifecycle_manager() -> AgentLifecycleManager:
    """Get the global lifecycle manager instance."""
    global _global_lifecycle_manager
    if _global_lifecycle_manager is None:
        _global_lifecycle_manager = AgentLifecycleManager()
    return _global_lifecycle_manager
