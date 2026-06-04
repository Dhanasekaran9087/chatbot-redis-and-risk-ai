"""
Integration tests for multi-agent systems.

Tests:
- Multi-agent communication
- Agent coordination
- Hierarchical agent structures
- Agent collaboration patterns
"""

import pytest
import asyncio
from uuid import uuid4

from agentic.core.base_agent import BaseAgent, AgentConfig
from agentic.core.lifecycle_manager import get_lifecycle_manager, SpawnPermission
from agentic.core.agent_factory import get_agent_factory, AgentSpecification
from agentic.communication.communication_manager import CommunicationManager
from agentic.communication.a2a_protocol import MessageType
from agentic.core.types import AgentCapability


class CoordinatorAgent(BaseAgent):
    """Coordinator agent for testing."""

    async def _build_state_graph(self):
        """Build state graph."""
        from langgraph.graph import StateGraph
        workflow = StateGraph(dict)
        workflow.add_node("start", lambda x: x)
        workflow.set_entry_point("start")
        workflow.set_finish_point("start")
        return workflow

    async def process(self, input_data):
        """Process input data."""
        return {"status": "coordinated", "input": input_data}

    async def coordinate_workers(self, num_workers=2):
        """Coordinate worker agents."""
        workers = await self.spawn_swarm(
            agent_type="worker",
            count=num_workers,
        )
        return workers


class WorkerAgent(BaseAgent):
    """Worker agent for testing."""

    async def _build_state_graph(self):
        """Build state graph."""
        from langgraph.graph import StateGraph
        workflow = StateGraph(dict)
        workflow.add_node("start", lambda x: x)
        workflow.set_entry_point("start")
        workflow.set_finish_point("start")
        return workflow

    async def process(self, input_data):
        """Process input data."""
        return {"status": "completed", "input": input_data}

    async def do_work(self, task):
        """Execute work."""
        return await self.process(task)


@pytest.fixture
async def lifecycle_manager():
    """Create lifecycle manager."""
    manager = get_lifecycle_manager()
    await manager.start()
    yield manager
    await manager.stop()


@pytest.fixture
async def agent_factory():
    """Create agent factory."""
    factory = get_agent_factory()
    factory.register_agent_class("coordinator", CoordinatorAgent)
    factory.register_agent_class("worker", WorkerAgent)
    yield factory


@pytest.mark.asyncio
async def test_multi_agent_spawning(lifecycle_manager, agent_factory):
    """Test spawning multiple agents."""
    # Create coordinator
    spec = AgentSpecification(
        agent_type="coordinator",
        name="coordinator",
    )

    coordinator = await agent_factory.create_from_specification(spec)

    await lifecycle_manager.register_agent(
        agent_id=coordinator.agent_id,
        agent_type="coordinator",
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Spawn workers
    workers = await coordinator.coordinate_workers(num_workers=3)

    assert len(workers) == 3

    # Cleanup
    await lifecycle_manager.unregister_agent(coordinator.agent_id, cascade=True)


@pytest.mark.asyncio
async def test_agent_communication(lifecycle_manager, agent_factory):
    """Test communication between agents."""
    comm_manager = CommunicationManager()
    await comm_manager.start()

    # Create agents
    spec1 = AgentSpecification(agent_type="worker", name="agent1")
    spec2 = AgentSpecification(agent_type="worker", name="agent2")

    agent1 = await agent_factory.create_from_specification(spec1)
    agent2 = await agent_factory.create_from_specification(spec2)

    # Register with lifecycle
    await lifecycle_manager.register_agent(agent1.agent_id, "worker")
    await lifecycle_manager.register_agent(agent2.agent_id, "worker")

    # Send message
    success = await comm_manager.send_message(
        sender_id=agent1.agent_id,
        sender_type="worker",
        recipient_id=agent2.agent_id,
        recipient_type="worker",
        message_type=MessageType.REQUEST,
        payload={"task": "process"},
    )

    # Cleanup
    await lifecycle_manager.unregister_agent(agent1.agent_id)
    await lifecycle_manager.unregister_agent(agent2.agent_id)
    await comm_manager.stop()


@pytest.mark.asyncio
async def test_hierarchical_agent_structure(lifecycle_manager, agent_factory):
    """Test creating hierarchical agent structures."""
    # Create root coordinator
    root_spec = AgentSpecification(
        agent_type="coordinator",
        name="root_coordinator",
    )

    root = await agent_factory.create_from_specification(root_spec)

    await lifecycle_manager.register_agent(
        agent_id=root.agent_id,
        agent_type="coordinator",
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Root spawns coordinators
    sub_coordinators = await root.spawn_swarm(
        agent_type="coordinator",
        count=2,
    )

    # Each coordinator spawns workers
    all_workers = []
    for coordinator in sub_coordinators:
        if hasattr(coordinator, 'coordinate_workers'):
            workers = await coordinator.coordinate_workers(num_workers=2)
            all_workers.extend(workers)

    # Verify hierarchy
    tree = lifecycle_manager.get_family_tree(root.agent_id)

    assert len(tree.get("children", [])) >= 2

    # Cleanup
    await lifecycle_manager.unregister_agent(root.agent_id, cascade=True)


@pytest.mark.asyncio
async def test_agent_collaboration_pattern(lifecycle_manager, agent_factory):
    """Test agents collaborating on a task."""
    # Create multiple workers
    workers = []

    for i in range(3):
        spec = AgentSpecification(
            agent_type="worker",
            name=f"worker_{i}",
        )
        worker = await agent_factory.create_from_specification(spec)

        await lifecycle_manager.register_agent(
            agent_id=worker.agent_id,
            agent_type="worker",
        )

        workers.append(worker)

    # Simulate collaboration
    tasks = [
        {"id": 1, "data": "task1"},
        {"id": 2, "data": "task2"},
        {"id": 3, "data": "task3"},
    ]

    results = []
    for worker, task in zip(workers, tasks):
        if hasattr(worker, 'do_work'):
            result = await worker.do_work(task)
            results.append(result)

    assert len(results) == 3

    # Cleanup
    for worker in workers:
        await lifecycle_manager.unregister_agent(worker.agent_id)
