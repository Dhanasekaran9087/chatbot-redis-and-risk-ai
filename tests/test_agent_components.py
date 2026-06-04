"""
Tests for agent components.

Tests:
- Base agent functionality
- Agent factory (templates, specifications, cloning)
- Agent pool (acquisition, release, auto-scaling)
- Agent registry
"""

import pytest
import asyncio
from uuid import uuid4

from agentic.core.base_agent import BaseAgent, AgentConfig
from agentic.core.agent_factory import (
    AgentFactory,
    AgentTemplate,
    AgentSpecification,
    get_agent_factory,
)
from agentic.core.agent_pool import AgentPool, PoolConfig, get_pool_manager
from agentic.core.registry import AgentRegistry, get_registry
from agentic.core.lifecycle_manager import (
    get_lifecycle_manager,
    SpawnPermission,
    CascadePolicy,
)
from agentic.core.types import AgentCapability, AgentStatus


# Test Agent Implementation
class TestAgent(BaseAgent):
    """Simple test agent."""

    async def _build_state_graph(self):
        """Build state graph."""
        from langgraph.graph import StateGraph
        # Create a minimal state graph for testing
        workflow = StateGraph(dict)
        workflow.add_node("start", lambda x: x)
        workflow.set_entry_point("start")
        workflow.set_finish_point("start")
        return workflow

    async def process(self, input_data):
        """Process input data."""
        return {"status": "completed", "result": "done", "input": input_data}

    async def execute_task(self, task_data):
        """Execute a task."""
        return await self.process(task_data)


# Base Agent Tests

@pytest.fixture
async def test_agent():
    """Create test agent."""
    config = AgentConfig(
        name="test_agent",
        description="Test agent",
        agent_type="test",
    )
    agent = TestAgent(config)
    yield agent


@pytest.mark.asyncio
async def test_agent_creation(test_agent):
    """Test agent creation."""
    assert test_agent.agent_id is not None
    assert test_agent.metadata.name == "test_agent"
    assert test_agent.state.status == AgentStatus.INITIALIZING


@pytest.mark.asyncio
async def test_agent_initialization(test_agent):
    """Test agent initialization."""
    await test_agent.initialize()

    assert test_agent.state.status in [AgentStatus.IDLE, AgentStatus.READY]


@pytest.mark.asyncio
async def test_agent_task_execution(test_agent):
    """Test agent task execution."""
    result = await test_agent.execute_task({"test": "data"})

    assert result["status"] == "completed"


@pytest.mark.asyncio
async def test_agent_termination(test_agent):
    """Test agent termination."""
    await test_agent.terminate()

    assert test_agent.state.status == AgentStatus.TERMINATED


@pytest.mark.asyncio
async def test_agent_health():
    """Test agent health status."""
    config = AgentConfig(
        name="health_test",
        description="Test agent",
        agent_type="test",
    )
    agent = TestAgent(config)

    health = agent.get_health()

    assert health.agent_id == agent.agent_id
    assert health.is_healthy is True


@pytest.mark.asyncio
async def test_agent_snapshot(test_agent):
    """Test agent snapshot."""
    snapshot = test_agent.get_snapshot()

    assert "agent_id" in snapshot
    assert "metadata" in snapshot
    assert "state" in snapshot


# Agent Factory Tests

@pytest.fixture
async def agent_factory():
    """Create agent factory for testing."""
    factory = AgentFactory()
    factory.register_agent_class("test", TestAgent)
    yield factory


@pytest.mark.asyncio
async def test_factory_register_template(agent_factory):
    """Test registering agent template."""
    template = AgentTemplate(
        template_id="worker_template",
        agent_type="test",
        description="Worker agent template",
        capabilities=[AgentCapability.EXECUTION],
    )

    agent_factory.register_template(template)

    retrieved = agent_factory.get_template("worker_template")
    assert retrieved is not None


@pytest.mark.asyncio
async def test_factory_create_from_template(agent_factory):
    """Test creating agent from template."""
    # Register template
    template = AgentTemplate(
        template_id="test_template",
        agent_type="test",
        description="Test template",
    )
    agent_factory.register_template(template)

    # Create from template
    agent = await agent_factory.create_from_template("test_template")

    assert agent is not None


@pytest.mark.asyncio
async def test_factory_create_from_specification(agent_factory):
    """Test creating agent from specification."""
    spec = AgentSpecification(
        agent_type="test",
        name="spec_agent",
        capabilities=[AgentCapability.EXECUTION],
    )

    agent = await agent_factory.create_from_specification(spec)

    assert agent is not None


@pytest.mark.asyncio
async def test_factory_create_swarm(agent_factory):
    """Test creating agent swarm."""
    template = AgentTemplate(
        template_id="swarm_template",
        agent_type="test",
        description="Swarm template",
    )
    agent_factory.register_template(template)

    agents = await agent_factory.create_swarm(
        template_id="swarm_template",
        count=3,
    )

    assert len(agents) == 3


# Agent Pool Tests

@pytest.fixture
async def agent_pool():
    """Create agent pool for testing."""
    spec = AgentSpecification(
        agent_type="test",
        capabilities=[],
    )

    config = PoolConfig(
        min_size=2,
        max_size=10,
        auto_scale=False,
    )

    factory = get_agent_factory()
    factory.register_agent_class("test", TestAgent)

    pool = AgentPool("test", spec, config)
    await pool.start()

    yield pool

    await pool.stop()


@pytest.mark.asyncio
async def test_pool_initialization(agent_pool):
    """Test pool initialization."""
    stats = agent_pool.get_statistics()

    assert stats["total_agents"] >= 2  # min_size


@pytest.mark.asyncio
async def test_pool_acquire_agent(agent_pool):
    """Test acquiring agent from pool."""
    agent = await agent_pool.acquire()

    assert agent is not None

    # Release back
    await agent_pool.release(agent)


@pytest.mark.asyncio
async def test_pool_acquire_release_cycle(agent_pool):
    """Test acquire-release cycle."""
    # Acquire
    agent1 = await agent_pool.acquire()
    agent2 = await agent_pool.acquire()

    stats = agent_pool.get_statistics()
    assert stats["in_use"] == 2

    # Release
    await agent_pool.release(agent1)
    await agent_pool.release(agent2)

    stats = agent_pool.get_statistics()
    assert stats["available"] >= 2


@pytest.mark.asyncio
async def test_pool_statistics(agent_pool):
    """Test pool statistics."""
    stats = agent_pool.get_statistics()

    assert "total_agents" in stats
    assert "available" in stats
    assert "in_use" in stats
    assert "utilization" in stats


# Agent Registry Tests

@pytest.fixture
def agent_registry():
    """Create agent registry for testing."""
    registry = AgentRegistry()
    yield registry


@pytest.mark.asyncio
async def test_registry_register_agent(agent_registry):
    """Test registering agent."""
    config = AgentConfig(
        name="test_agent",
        description="Test agent",
        agent_type="test",
    )
    agent = TestAgent(config)

    await agent_registry.register(agent)

    assert agent_registry.get_agent(agent.agent_id) is not None


@pytest.mark.asyncio
async def test_registry_unregister_agent(agent_registry):
    """Test unregistering agent."""
    config = AgentConfig(
        name="test_agent",
        description="Test agent",
        agent_type="test",
    )
    agent = TestAgent(config)

    await agent_registry.register(agent)
    await agent_registry.unregister(agent.agent_id)

    assert agent_registry.get_agent(agent.agent_id) is None


@pytest.mark.asyncio
async def test_registry_find_by_capability(agent_registry):
    """Test finding agents by capability."""
    config = AgentConfig(
        name="executor",
        description="Executor agent",
        agent_type="executor",
        capabilities=[AgentCapability.EXECUTION],
    )
    agent = TestAgent(config)

    await agent_registry.register(agent)

    agents = agent_registry.find_by_capability(AgentCapability.EXECUTION)

    assert len(agents) > 0


@pytest.mark.asyncio
async def test_registry_get_all_agents(agent_registry):
    """Test getting all agents."""
    # Register multiple agents
    for i in range(3):
        config = AgentConfig(
            name=f"agent_{i}",
            description="Test agent",
            agent_type="test",
        )
        agent = TestAgent(config)
        await agent_registry.register(agent)

    agents = agent_registry.get_all_agents()

    assert len(agents) >= 3
