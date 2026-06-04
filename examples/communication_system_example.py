"""
Example demonstrating the inter-agent communication system.

Shows:
- Message bus for basic routing
- Message broker with delivery guarantees
- Priority messaging
- Pub/Sub patterns
- Dead letter queue
- Communication manager
- Capability discovery
- Task delegation
"""

import asyncio
from uuid import uuid4

from agentic.communication.a2a_protocol import (
    A2AMessage,
    AgentIdentifier,
    MessagePriority,
    MessageType,
    TaskDelegationRequest,
)
from agentic.communication.communication_manager import CommunicationManager
from agentic.communication.message_broker import DeliveryMode, MessageBroker
from agentic.communication.message_bus import MessageBus
from agentic.core.types import AgentCapability
from agentic.observability.logger import AgenticLogger


async def example_message_bus_basic():
    """Example of basic message bus usage."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="message_bus_basic")

    # Create message bus
    bus = MessageBus()
    await bus.initialize()

    # Create agents
    agent1_id = uuid4()
    agent2_id = uuid4()

    # Message received counter
    messages_received = []

    # Register agents with handlers
    async def agent1_handler(message: A2AMessage):
        logger.info(
            "agent1_received_message",
            message_id=message.id,
            from_agent=message.sender.id,
            content=message.payload,
        )
        messages_received.append(message)

    async def agent2_handler(message: A2AMessage):
        logger.info(
            "agent2_received_message",
            message_id=message.id,
            from_agent=message.sender.id,
            content=message.payload,
        )
        messages_received.append(message)

    bus.register_agent(agent1_id, agent1_handler)
    bus.register_agent(agent2_id, agent2_handler)

    # Send message from agent1 to agent2
    message = A2AMessage(
        sender=AgentIdentifier(id=agent1_id, type="sender"),
        recipient=AgentIdentifier(id=agent2_id, type="receiver"),
        message_type=MessageType.REQUEST,
        payload={"action": "process", "data": "Hello, Agent2!"},
    )

    success = await bus.send_message(message)
    logger.info("message_sent", success=success)

    # Give time for processing
    await asyncio.sleep(0.5)

    # Check queue status
    status = bus.get_queue_status(agent2_id)
    logger.info("queue_status", status=status)

    # Get statistics
    stats = bus.get_statistics()
    logger.info("bus_statistics", stats=stats)

    await bus.shutdown()


async def example_priority_messaging():
    """Example of priority-based message delivery."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="priority_messaging")

    # Create broker with priority support
    broker = MessageBroker()
    await broker.initialize()

    agent_id = uuid4()
    received_order = []

    # Register agent
    async def agent_handler(message: A2AMessage):
        priority = message.metadata.priority
        content = message.payload.get("content")
        received_order.append((priority, content))
        logger.info(
            "message_received",
            priority=priority.value,
            content=content,
        )

    broker.register_agent(agent_id, agent_handler)

    # Send messages with different priorities
    sender_id = uuid4()

    messages = [
        ("Low priority message", MessagePriority.LOW),
        ("Critical message!", MessagePriority.CRITICAL),
        ("Medium priority message", MessagePriority.MEDIUM),
        ("High priority message", MessagePriority.HIGH),
        ("Another low priority", MessagePriority.LOW),
    ]

    for content, priority in messages:
        message = A2AMessage(
            sender=AgentIdentifier(id=sender_id, type="sender"),
            recipient=AgentIdentifier(id=agent_id, type="receiver"),
            message_type=MessageType.INFORM,
            payload={"content": content},
        )
        message.metadata.priority = priority

        await broker.publish(message)

    # Wait for processing
    await asyncio.sleep(1.0)

    logger.info("message_processing_order", order=received_order)

    await broker.shutdown()


async def example_delivery_modes():
    """Example of different delivery modes."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="delivery_modes")

    broker = MessageBroker()
    await broker.initialize()

    agent_id = uuid4()
    delivery_count = {"count": 0}

    # Register agent that fails first attempt
    async def flaky_handler(message: A2AMessage):
        delivery_count["count"] += 1
        content = message.payload.get("content")

        if delivery_count["count"] == 1:
            # Fail first delivery
            logger.info("first_delivery_failed", content=content)
            raise Exception("Simulated failure")
        else:
            # Succeed on retry
            logger.info("delivery_succeeded_on_retry", content=content)

    broker.register_agent(agent_id, flaky_handler)

    sender_id = uuid4()

    # Test AT_LEAST_ONCE delivery (with retries)
    message = A2AMessage(
        sender=AgentIdentifier(id=sender_id, type="sender"),
        recipient=AgentIdentifier(id=agent_id, type="receiver"),
        message_type=MessageType.REQUEST,
        payload={"content": "Retry me if I fail"},
    )

    await broker.publish(message, delivery_mode=DeliveryMode.AT_LEAST_ONCE)

    # Wait for retries
    await asyncio.sleep(3.0)

    logger.info("total_delivery_attempts", count=delivery_count["count"])

    await broker.shutdown()


async def example_pub_sub():
    """Example of pub/sub messaging."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="pub_sub")

    bus = MessageBus()
    await bus.initialize()

    # Create subscribers
    subscriber_ids = [uuid4() for _ in range(3)]
    messages_by_subscriber = {sid: [] for sid in subscriber_ids}

    # Register subscribers
    for sub_id in subscriber_ids:
        async def make_handler(subscriber_id):
            async def handler(message: A2AMessage):
                topic = message.payload.get("topic")
                content = message.payload.get("content")
                messages_by_subscriber[subscriber_id].append(content)
                logger.info(
                    "subscriber_received",
                    subscriber_id=subscriber_id,
                    topic=topic,
                    content=content,
                )
            return handler

        handler = await make_handler(sub_id)
        bus.register_agent(sub_id, handler)
        bus.subscribe(sub_id, "system_alerts")

    # Publisher
    publisher_id = uuid4()

    # Broadcast message
    message = A2AMessage(
        sender=AgentIdentifier(id=publisher_id, type="publisher"),
        recipient=AgentIdentifier(id=uuid4(), type="broadcast"),
        message_type=MessageType.BROADCAST,
        payload={
            "topic": "system_alerts",
            "content": "System maintenance scheduled",
        },
    )

    await bus.send_message(message)

    # Wait for delivery
    await asyncio.sleep(0.5)

    # Check all subscribers received the message
    for sub_id in subscriber_ids:
        count = len(messages_by_subscriber[sub_id])
        logger.info("subscriber_message_count", subscriber_id=sub_id, count=count)

    await bus.shutdown()


async def example_dead_letter_queue():
    """Example of dead letter queue for failed messages."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="dead_letter_queue")

    bus = MessageBus(enable_dlq=True)
    await bus.initialize()

    # Send message to non-existent agent
    sender_id = uuid4()
    nonexistent_agent_id = uuid4()

    message = A2AMessage(
        sender=AgentIdentifier(id=sender_id, type="sender"),
        recipient=AgentIdentifier(id=nonexistent_agent_id, type="receiver"),
        message_type=MessageType.REQUEST,
        payload={"data": "This will fail"},
    )

    success = await bus.send_message(message)
    logger.info("message_sent_to_nonexistent_agent", success=success)

    # Check dead letter queue
    dlq = bus.get_dead_letter_queue()
    logger.info("dead_letter_queue_size", size=len(dlq))

    if dlq:
        dlq_message = dlq[0]
        logger.info(
            "dlq_message_details",
            original_message_id=dlq_message.original_message.id,
            failure_reason=dlq_message.failure_reason,
        )

        # Try to retry
        bus.register_agent(nonexistent_agent_id, lambda m: logger.info("message_received"))
        success = bus.retry_dlq_message(0)
        logger.info("dlq_retry_result", success=success)

    await bus.shutdown()


async def example_communication_manager():
    """Example of using the communication manager."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="communication_manager")

    # Create communication manager
    comm_mgr = CommunicationManager(use_broker=True)
    await comm_mgr.initialize()

    # Create agents
    agent1_id = uuid4()
    agent2_id = uuid4()

    async def agent1_handler(message: A2AMessage):
        logger.info(
            "agent1_handler",
            message_type=message.message_type.value,
            payload=message.payload,
        )

    async def agent2_handler(message: A2AMessage):
        logger.info(
            "agent2_handler",
            message_type=message.message_type.value,
            payload=message.payload,
        )

    # Register agents with capabilities
    comm_mgr.register_agent(
        agent_id=agent1_id,
        agent_type="analyzer",
        handler=agent1_handler,
        capabilities=["data_analysis", "reporting"],
    )

    comm_mgr.register_agent(
        agent_id=agent2_id,
        agent_type="executor",
        handler=agent2_handler,
        capabilities=["task_execution", "data_processing"],
    )

    # Send request
    await comm_mgr.send_request(
        sender_id=agent1_id,
        sender_type="analyzer",
        recipient_id=agent2_id,
        recipient_type="executor",
        payload={"action": "process_data", "data": [1, 2, 3, 4, 5]},
    )

    # Wait for processing
    await asyncio.sleep(0.5)

    # Discover agents by capability
    data_processors = comm_mgr.discover_agents(
        required_capabilities=["data_processing"]
    )
    logger.info("discovered_agents", count=len(data_processors))

    # Get statistics
    stats = comm_mgr.get_statistics()
    logger.info("communication_stats", stats=stats)

    await comm_mgr.shutdown()


async def example_task_delegation():
    """Example of task delegation with capability matching."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="task_delegation")

    comm_mgr = CommunicationManager()
    await comm_mgr.initialize()

    # Create specialized agents
    agent_ids = {
        "analyzer": uuid4(),
        "executor": uuid4(),
        "reporter": uuid4(),
    }

    async def generic_handler(agent_type):
        async def handler(message: A2AMessage):
            logger.info(
                f"{agent_type}_received_delegation",
                message_type=message.message_type.value,
                payload=message.payload,
            )
        return handler

    # Register agents with different capabilities
    comm_mgr.register_agent(
        agent_id=agent_ids["analyzer"],
        agent_type="analyzer",
        handler=await generic_handler("analyzer"),
        capabilities=["analysis", "reasoning"],
    )

    comm_mgr.register_agent(
        agent_id=agent_ids["executor"],
        agent_type="executor",
        handler=await generic_handler("executor"),
        capabilities=["execution", "task_processing"],
    )

    comm_mgr.register_agent(
        agent_id=agent_ids["reporter"],
        agent_type="reporter",
        handler=await generic_handler("reporter"),
        capabilities=["reporting", "visualization"],
    )

    # Create task that needs execution capability
    task = TaskDelegationRequest(
        task_type="data_processing",
        task_description="Process customer data",
        required_capabilities=["execution", "task_processing"],
        input_data={"dataset": "customers.csv"},
    )

    # Delegate task (will find executor agent)
    coordinator_id = uuid4()
    success = await comm_mgr.delegate_task(
        sender_id=coordinator_id,
        sender_type="coordinator",
        task=task,
    )

    logger.info("task_delegation_result", success=success)

    # Wait for processing
    await asyncio.sleep(0.5)

    await comm_mgr.shutdown()


async def main():
    """Run all communication examples."""
    await example_message_bus_basic()
    print("\n" + "=" * 60 + "\n")

    await example_priority_messaging()
    print("\n" + "=" * 60 + "\n")

    await example_delivery_modes()
    print("\n" + "=" * 60 + "\n")

    await example_pub_sub()
    print("\n" + "=" * 60 + "\n")

    await example_dead_letter_queue()
    print("\n" + "=" * 60 + "\n")

    await example_communication_manager()
    print("\n" + "=" * 60 + "\n")

    await example_task_delegation()


if __name__ == "__main__":
    asyncio.run(main())
