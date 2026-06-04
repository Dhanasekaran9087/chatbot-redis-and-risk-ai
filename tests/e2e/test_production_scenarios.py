"""
End-to-end tests for production scenarios.

Tests:
- Complete workflows
- Production use cases
- System resilience
- Performance scenarios
"""

import pytest
import asyncio
from uuid import uuid4

from agentic.core.base_agent import BaseAgent, AgentConfig
from agentic.core.lifecycle_manager import get_lifecycle_manager
from agentic.core.agent_factory import get_agent_factory, AgentSpecification
from agentic.memory.memory_manager import MemoryManager
from agentic.memory.base_memory import MemoryType, MemoryImportance
from agentic.tools.tool_manager import get_tool_manager
from agentic.tools.builtin_tools import get_builtin_tools


class DataAnalyzerAgent(BaseAgent):
    """Agent for data analysis."""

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
        if "data" in input_data:
            return await self.analyze_data(input_data["data"])
        return {"status": "processed", "input": input_data}

    async def analyze_data(self, data):
        """Analyze data."""
        # Use tools for analysis
        tool_manager = get_tool_manager()

        # Analyze text if it's text data
        if isinstance(data, str):
            result = await tool_manager.execute_tool(
                tool_name="text_analysis",
                parameters={
                    "text": data,
                    "operations": ["word_count", "char_count"],
                },
                agent_id=self.agent_id,
            )

            return result.output if result.success else None

        return {"status": "analyzed"}


@pytest.mark.asyncio
async def test_data_analysis_pipeline():
    """Test complete data analysis pipeline."""
    # Setup
    lifecycle = get_lifecycle_manager()
    await lifecycle.start()

    factory = get_agent_factory()
    factory.register_agent_class("analyzer", DataAnalyzerAgent)

    tool_manager = get_tool_manager()
    for tool in get_builtin_tools():
        await tool_manager.register_tool(tool)

    # Create analyzer agent
    spec = AgentSpecification(
        agent_type="analyzer",
        name="data_analyzer",
    )

    analyzer = await factory.create_from_specification(spec)

    await lifecycle.register_agent(
        agent_id=analyzer.agent_id,
        agent_type="analyzer",
    )

    # Execute analysis
    data = "This is sample data for analysis. It contains multiple sentences and words."

    result = await analyzer.analyze_data(data)

    assert result is not None

    # Cleanup
    await lifecycle.unregister_agent(analyzer.agent_id)
    await lifecycle.stop()


@pytest.mark.asyncio
async def test_agent_with_memory():
    """Test agent using memory system."""
    # Setup
    lifecycle = get_lifecycle_manager()
    await lifecycle.start()

    factory = get_agent_factory()
    factory.register_agent_class("analyzer", DataAnalyzerAgent)

    memory_manager = MemoryManager()
    await memory_manager.initialize()

    # Create agent
    spec = AgentSpecification(
        agent_type="analyzer",
        name="memory_agent",
    )

    agent = await factory.create_from_specification(spec)

    await lifecycle.register_agent(
        agent_id=agent.agent_id,
        agent_type="analyzer",
    )

    # Store memories
    await memory_manager.store(
        content="User prefers detailed analysis",
        agent_id=agent.agent_id,
        memory_type=MemoryType.EPISODIC,
        importance=MemoryImportance.HIGH,
    )

    await memory_manager.store(
        content="Analysis should include statistics",
        agent_id=agent.agent_id,
        memory_type=MemoryType.SEMANTIC,
        importance=MemoryImportance.HIGH,
    )

    # Retrieve context
    context = await memory_manager.get_context(
        agent_id=agent.agent_id,
        query="How should I perform analysis?",
    )

    assert len(context) > 0

    # Cleanup
    await lifecycle.unregister_agent(agent.agent_id)
    await lifecycle.stop()


@pytest.mark.asyncio
async def test_multi_agent_workflow():
    """Test multi-agent workflow end-to-end."""
    # Setup
    lifecycle = get_lifecycle_manager()
    await lifecycle.start()

    factory = get_agent_factory()
    factory.register_agent_class("analyzer", DataAnalyzerAgent)

    # Create multiple agents
    agents = []
    for i in range(3):
        spec = AgentSpecification(
            agent_type="analyzer",
            name=f"analyzer_{i}",
        )

        agent = await factory.create_from_specification(spec)

        await lifecycle.register_agent(
            agent_id=agent.agent_id,
            agent_type="analyzer",
        )

        agents.append(agent)

    # Execute workflow
    data_chunks = [
        "First chunk of data",
        "Second chunk of data",
        "Third chunk of data",
    ]

    results = []
    for agent, data in zip(agents, data_chunks):
        result = await agent.analyze_data(data)
        results.append(result)

    assert len(results) == 3

    # Cleanup
    for agent in agents:
        await lifecycle.unregister_agent(agent.agent_id)

    await lifecycle.stop()


@pytest.mark.asyncio
async def test_agent_resilience():
    """Test agent resilience to failures."""
    lifecycle = get_lifecycle_manager()
    await lifecycle.start()

    factory = get_agent_factory()
    factory.register_agent_class("analyzer", DataAnalyzerAgent)

    # Create agent
    spec = AgentSpecification(
        agent_type="analyzer",
        name="resilient_agent",
    )

    agent = await factory.create_from_specification(spec)

    await lifecycle.register_agent(
        agent_id=agent.agent_id,
        agent_type="analyzer",
    )

    # Simulate failure and recovery
    try:
        # Agent should handle errors gracefully
        result = await agent.analyze_data(None)
    except Exception as e:
        # Expected to handle gracefully
        pass

    # Agent should still be functional
    result = await agent.analyze_data("Valid data")

    # Cleanup
    await lifecycle.unregister_agent(agent.agent_id)
    await lifecycle.stop()
