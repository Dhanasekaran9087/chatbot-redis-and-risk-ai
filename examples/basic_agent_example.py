"""
Basic example demonstrating the agentic framework.

Shows:
- Creating agents
- A2A communication
- Checkpointing
- Recovery
- Observability
"""

import asyncio
from uuid import UUID

from agentic.agents.simple_agent import SimpleAgent
from agentic.communication.a2a_protocol import (
    A2AMessage,
    AgentIdentifier,
    MessageRouter,
    MessageType,
)
from agentic.core.base_agent import AgentConfig
from agentic.core.registry import get_registry
from agentic.core.types import AgentCapability
from agentic.observability.logger import AgenticLogger
from agentic.recovery.checkpoint_manager import CheckpointManager, FileCheckpointStorage


async def main():
    """Run the basic example."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="basic_agent")

    # Initialize registry
    registry = get_registry()
    await registry.start_monitoring()

    # Initialize checkpoint manager
    checkpoint_storage = FileCheckpointStorage()
    checkpoint_manager = CheckpointManager(checkpoint_storage)

    # Create first agent
    agent1_config = AgentConfig(
        name="Agent1",
        description="First test agent",
        agent_type="simple",
        capabilities=[AgentCapability.EXECUTION, AgentCapability.COMMUNICATION],
    )

    agent1 = SimpleAgent(agent1_config)
    await agent1.initialize()

    logger.info("agent_created", agent_id=agent1.agent_id, name=agent1.metadata.name)

    # Register agent
    await registry.register(
        agent_id=agent1.agent_id,
        agent_type="simple",
        capabilities=agent1.metadata.capabilities,
        endpoint=agent1,
    )

    # Send heartbeat
    await registry.heartbeat(agent1.agent_id, agent1.get_health())

    # Execute a task
    task_result = await agent1.execute_task(
        task_id="task_1",
        task_data={"input": "Hello, Agent1!"},
    )

    logger.info(
        "task_completed",
        task_id="task_1",
        success=task_result.success,
        result=task_result.result,
    )

    # Create a checkpoint
    checkpoint_id = await checkpoint_manager.create_checkpoint(
        agent_id=agent1.agent_id,
        state_data=agent1.get_snapshot(),
        tags=["example", "manual"],
    )

    logger.info("checkpoint_created", checkpoint_id=checkpoint_id)

    # Create second agent
    agent2_config = AgentConfig(
        name="Agent2",
        description="Second test agent",
        agent_type="simple",
        capabilities=[AgentCapability.EXECUTION, AgentCapability.COMMUNICATION],
    )

    agent2 = SimpleAgent(agent2_config)
    await agent2.initialize()

    logger.info("agent_created", agent_id=agent2.agent_id, name=agent2.metadata.name)

    # Register second agent
    await registry.register(
        agent_id=agent2.agent_id,
        agent_type="simple",
        capabilities=agent2.metadata.capabilities,
        endpoint=agent2,
    )

    # Setup message router
    router = MessageRouter()
    router.register_agent(agent1.agent_id, agent1.receive_message)
    router.register_agent(agent2.agent_id, agent2.receive_message)

    # Send a message from agent1 to agent2
    message = A2AMessage(
        sender=AgentIdentifier(id=agent1.agent_id, type="simple", name="Agent1"),
        recipient=AgentIdentifier(id=agent2.agent_id, type="simple", name="Agent2"),
        message_type=MessageType.REQUEST,
        payload={"action": "process", "data": "Hello from Agent1!"},
    )

    logger.info(
        "sending_message",
        sender=agent1.agent_id,
        recipient=agent2.agent_id,
        message_type=message.message_type.value,
    )

    await router.route_message(message)

    # Get registry statistics
    stats = registry.get_statistics()
    logger.info("registry_stats", stats=stats)

    # Find agents by capability
    executors = registry.find_by_capability(AgentCapability.EXECUTION)
    logger.info("agents_found", capability="EXECUTION", count=len(executors))

    # Load checkpoint
    loaded_checkpoint = await checkpoint_manager.load_checkpoint(checkpoint_id)
    if loaded_checkpoint:
        logger.info(
            "checkpoint_loaded",
            checkpoint_id=checkpoint_id,
            version=loaded_checkpoint.version,
        )

    # Graceful shutdown
    await agent1.terminate()
    await agent2.terminate()

    await registry.stop_monitoring()

    logger.info("example_completed")


if __name__ == "__main__":
    asyncio.run(main())
