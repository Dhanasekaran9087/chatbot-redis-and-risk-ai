"""
Message routing system.

Provides:
- Direct message routing
- Capability-based routing
- Load balancing across agents
"""

from collections import defaultdict
from typing import Dict, List, Optional
from uuid import UUID

from agentic.communication.a2a_protocol import A2AMessage
from agentic.core.types import AgentCapability


class MessageRouter:
    """
    Routes messages to appropriate agents.

    Features:
    - Direct routing by agent ID
    - Capability-based routing
    - Round-robin load balancing
    """

    def __init__(self):
        # Map agent_id -> (type, capabilities)
        self._agents: Dict[UUID, tuple[str, List[AgentCapability]]] = {}

        # Map capability -> list of agent IDs
        self._capability_index: Dict[AgentCapability, List[UUID]] = defaultdict(list)

        # Round-robin counter for load balancing
        self._round_robin_counters: Dict[AgentCapability, int] = defaultdict(int)

    async def register_agent(
        self,
        agent_id: UUID,
        agent_type: str,
        capabilities: List[AgentCapability],
    ) -> None:
        """
        Register an agent with its capabilities.

        Args:
            agent_id: Agent identifier
            agent_type: Type of agent
            capabilities: List of capabilities
        """
        self._agents[agent_id] = (agent_type, capabilities)

        # Index by capabilities
        for capability in capabilities:
            if agent_id not in self._capability_index[capability]:
                self._capability_index[capability].append(agent_id)

    async def unregister_agent(self, agent_id: UUID) -> None:
        """
        Unregister an agent.

        Args:
            agent_id: Agent identifier
        """
        if agent_id not in self._agents:
            return

        # Remove from capability index
        _, capabilities = self._agents[agent_id]
        for capability in capabilities:
            if agent_id in self._capability_index[capability]:
                self._capability_index[capability].remove(agent_id)

        # Remove from agents
        del self._agents[agent_id]

    async def route(self, message: A2AMessage) -> Optional[UUID]:
        """
        Route a message to the appropriate agent.

        Args:
            message: A2A message to route

        Returns:
            Target agent ID, or None if no route found
        """
        recipient = message.recipient

        # Check if recipient is a capability-based route
        # Format: "capability:CAPABILITY_NAME"
        if recipient.type.startswith("capability:"):
            capability_name = recipient.type.split(":", 1)[1].lower()
            try:
                capability = AgentCapability(capability_name)
                return await self._route_by_capability(capability)
            except ValueError:
                pass

        # Check if recipient type matches any registered agent (for type-based routing)
        if not recipient.type.startswith("capability:"):
            for agent_id, (agent_type, _) in self._agents.items():
                if agent_type == recipient.type:
                    return agent_id

        # For direct messages with explicit recipient ID, return the recipient ID
        # This allows routing even if the agent isn't registered
        return recipient.id

    async def _route_by_capability(
        self, capability: AgentCapability
    ) -> Optional[UUID]:
        """
        Route to an agent with specified capability using round-robin.

        Args:
            capability: Required capability

        Returns:
            Agent ID, or None if no agent has capability
        """
        agents = self._capability_index.get(capability, [])
        if not agents:
            return None

        # Round-robin load balancing
        counter = self._round_robin_counters[capability]
        agent_id = agents[counter % len(agents)]
        self._round_robin_counters[capability] = counter + 1

        return agent_id

    def get_agents_with_capability(
        self, capability: AgentCapability
    ) -> List[UUID]:
        """
        Get all agents with a specific capability.

        Args:
            capability: Capability to search for

        Returns:
            List of agent IDs
        """
        return list(self._capability_index.get(capability, []))

    def get_agent_capabilities(self, agent_id: UUID) -> List[AgentCapability]:
        """
        Get capabilities for an agent.

        Args:
            agent_id: Agent identifier

        Returns:
            List of capabilities, or empty list if agent not found
        """
        if agent_id not in self._agents:
            return []

        _, capabilities = self._agents[agent_id]
        return capabilities
