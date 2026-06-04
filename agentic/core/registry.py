"""
Agent Registry with health monitoring and service discovery.

Provides:
- Agent registration and discovery
- Health monitoring with heartbeat
- Capability-based routing
- Load balancing
- Lifecycle management
"""

import asyncio
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Set
from uuid import UUID

from agentic.communication.a2a_protocol import AgentCapabilityAdvertisement
from agentic.core.types import AgentCapability, AgentStatus, HealthStatus


class AgentRegistration:
    """Agent registration record."""

    def __init__(
        self,
        agent_id: UUID,
        agent_type: str,
        capabilities: List[AgentCapability],
        endpoint: Any,
    ):
        self.agent_id = agent_id
        self.agent_type = agent_type
        self.capabilities = capabilities
        self.endpoint = endpoint
        self.registered_at = datetime.utcnow()
        self.last_heartbeat = datetime.utcnow()
        self.status = AgentStatus.ACTIVE
        self.health: Optional[HealthStatus] = None
        self.metadata: Dict[str, Any] = {}
        self.advertisement: Optional[AgentCapabilityAdvertisement] = None

    def is_healthy(self, timeout_seconds: int = 60) -> bool:
        """Check if agent is healthy based on heartbeat."""
        timeout_delta = timedelta(seconds=timeout_seconds)
        return (datetime.utcnow() - self.last_heartbeat) < timeout_delta

    def update_heartbeat(self) -> None:
        """Update last heartbeat timestamp."""
        self.last_heartbeat = datetime.utcnow()


class AgentRegistry:
    """
    Central registry for agent discovery and health monitoring.
    """

    def __init__(self, heartbeat_timeout_seconds: int = 60):
        self._agents: Dict[UUID, AgentRegistration] = {}
        self._capabilities_index: Dict[AgentCapability, Set[UUID]] = defaultdict(set)
        self._type_index: Dict[str, Set[UUID]] = defaultdict(set)
        self._heartbeat_timeout = heartbeat_timeout_seconds
        self._monitoring_task: Optional[asyncio.Task] = None

    async def start_monitoring(self) -> None:
        """Start background health monitoring."""
        if self._monitoring_task is None:
            self._monitoring_task = asyncio.create_task(self._health_monitor_loop())

    async def stop_monitoring(self) -> None:
        """Stop background health monitoring."""
        if self._monitoring_task:
            self._monitoring_task.cancel()
            try:
                await self._monitoring_task
            except asyncio.CancelledError:
                pass
            self._monitoring_task = None

    async def register(
        self,
        agent_or_id: Any,  # Can be agent object or UUID
        agent_type: Optional[str] = None,
        capabilities: Optional[List[AgentCapability]] = None,
        endpoint: Any = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """
        Register a new agent.

        Can be called with either:
        - An agent object: register(agent)
        - Individual parameters: register(agent_id, agent_type, capabilities, endpoint)
        """
        # Check if first parameter is an agent object
        if hasattr(agent_or_id, 'agent_id') and hasattr(agent_or_id, 'config'):
            # Agent object
            agent = agent_or_id
            agent_id = agent.agent_id
            agent_type = agent.config.agent_type
            capabilities = agent.config.capabilities or []
            endpoint = agent
            metadata = metadata or {}
        else:
            # Individual parameters
            agent_id = agent_or_id
            if agent_type is None or capabilities is None:
                raise ValueError("agent_type and capabilities are required when not passing agent object")

        registration = AgentRegistration(
            agent_id=agent_id,
            agent_type=agent_type,
            capabilities=capabilities,
            endpoint=endpoint,
        )

        if metadata:
            registration.metadata = metadata

        self._agents[agent_id] = registration

        # Update indices
        for capability in capabilities:
            self._capabilities_index[capability].add(agent_id)
        self._type_index[agent_type].add(agent_id)

    async def unregister(self, agent_id: UUID) -> None:
        """Unregister an agent."""
        if agent_id in self._agents:
            registration = self._agents[agent_id]

            # Remove from indices
            for capability in registration.capabilities:
                self._capabilities_index[capability].discard(agent_id)
            self._type_index[registration.agent_type].discard(agent_id)

            # Remove registration
            del self._agents[agent_id]

    async def heartbeat(self, agent_id: UUID, health: Optional[HealthStatus] = None) -> None:
        """Update agent heartbeat."""
        if agent_id in self._agents:
            registration = self._agents[agent_id]
            registration.update_heartbeat()
            if health:
                registration.health = health
                registration.status = health.status

    def get_agent(self, agent_id: UUID) -> Optional[AgentRegistration]:
        """Get agent registration by ID."""
        return self._agents.get(agent_id)

    def find_by_capability(
        self,
        capability: AgentCapability,
        require_healthy: bool = True,
    ) -> List[AgentRegistration]:
        """Find agents by capability."""
        agent_ids = self._capabilities_index.get(capability, set())
        agents = [self._agents[aid] for aid in agent_ids if aid in self._agents]

        if require_healthy:
            agents = [a for a in agents if a.is_healthy(self._heartbeat_timeout)]

        return agents

    def find_by_type(
        self,
        agent_type: str,
        require_healthy: bool = True,
    ) -> List[AgentRegistration]:
        """Find agents by type."""
        agent_ids = self._type_index.get(agent_type, set())
        agents = [self._agents[aid] for aid in agent_ids if aid in self._agents]

        if require_healthy:
            agents = [a for a in agents if a.is_healthy(self._heartbeat_timeout)]

        return agents

    def find_best_agent(
        self,
        required_capabilities: List[AgentCapability],
        agent_type: Optional[str] = None,
    ) -> Optional[AgentRegistration]:
        """
        Find the best agent for a task based on capabilities and load.

        Uses a simple scoring system:
        - Must have all required capabilities
        - Prefer agents with fewer active tasks
        - Prefer agents of the specified type
        """
        candidates = []

        # Get all agents
        for agent in self._agents.values():
            if not agent.is_healthy(self._heartbeat_timeout):
                continue

            # Check capabilities
            has_all_capabilities = all(
                cap in agent.capabilities for cap in required_capabilities
            )
            if not has_all_capabilities:
                continue

            # Check type if specified
            if agent_type and agent.agent_type != agent_type:
                continue

            candidates.append(agent)

        if not candidates:
            return None

        # Score candidates (lower is better)
        def score_agent(agent: AgentRegistration) -> float:
            score = 0.0

            # Prefer agents with fewer active tasks
            if agent.health:
                score += agent.health.active_tasks * 10

            # Prefer agents with lower error count
            if agent.health:
                score += agent.health.error_count * 5

            return score

        # Return best candidate
        return min(candidates, key=score_agent)

    def get_all_healthy_agents(self) -> List[AgentRegistration]:
        """Get all healthy agents."""
        return [
            agent
            for agent in self._agents.values()
            if agent.is_healthy(self._heartbeat_timeout)
        ]

    def get_all_agents(self) -> List[AgentRegistration]:
        """Get all registered agents (including unhealthy ones)."""
        return list(self._agents.values())

    def get_statistics(self) -> Dict[str, Any]:
        """Get registry statistics."""
        healthy_agents = self.get_all_healthy_agents()

        return {
            "total_agents": len(self._agents),
            "healthy_agents": len(healthy_agents),
            "unhealthy_agents": len(self._agents) - len(healthy_agents),
            "agents_by_type": {
                agent_type: len(agent_ids)
                for agent_type, agent_ids in self._type_index.items()
            },
            "agents_by_capability": {
                capability.value: len(agent_ids)
                for capability, agent_ids in self._capabilities_index.items()
            },
        }

    async def _health_monitor_loop(self) -> None:
        """Background task to monitor agent health."""
        while True:
            try:
                await asyncio.sleep(10)  # Check every 10 seconds

                # Check all agents
                unhealthy_agents = []
                for agent_id, registration in self._agents.items():
                    if not registration.is_healthy(self._heartbeat_timeout):
                        unhealthy_agents.append(agent_id)
                        registration.status = AgentStatus.ERROR

                # Log unhealthy agents
                if unhealthy_agents:
                    print(f"Unhealthy agents detected: {unhealthy_agents}")

                # Auto-recovery could be triggered here

            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"Health monitor error: {e}")

    def advertise_capability(
        self,
        agent_id: UUID,
        advertisement: AgentCapabilityAdvertisement,
    ) -> None:
        """Store capability advertisement for an agent."""
        if agent_id in self._agents:
            self._agents[agent_id].advertisement = advertisement

    def discover_agents(
        self,
        required_capabilities: Optional[List[str]] = None,
        agent_type: Optional[str] = None,
        min_success_rate: float = 0.9,
        max_response_time_ms: Optional[float] = None,
    ) -> List[AgentRegistration]:
        """
        Discover agents based on advertised capabilities.
        """
        candidates = []

        for agent in self._agents.values():
            if not agent.is_healthy(self._heartbeat_timeout):
                continue

            # Check advertisement
            if not agent.advertisement:
                continue

            adv = agent.advertisement

            # Filter by type
            if agent_type and adv.agent_type != agent_type:
                continue

            # Filter by capabilities
            if required_capabilities:
                has_all = all(cap in adv.capabilities for cap in required_capabilities)
                if not has_all:
                    continue

            # Filter by success rate
            if adv.success_rate < min_success_rate:
                continue

            # Filter by response time
            if max_response_time_ms and adv.average_response_time_ms > max_response_time_ms:
                continue

            candidates.append(agent)

        return candidates


# Global registry instance
_global_registry: Optional[AgentRegistry] = None


def get_registry() -> AgentRegistry:
    """Get the global agent registry instance."""
    global _global_registry
    if _global_registry is None:
        _global_registry = AgentRegistry()
    return _global_registry
