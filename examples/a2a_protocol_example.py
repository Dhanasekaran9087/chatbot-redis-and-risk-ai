"""
Example demonstrating A2A protocol features.

Shows:
- Message types (REQUEST, RESPONSE, DELEGATE, BROADCAST)
- Capability advertisement
- Task delegation
- Contract-based communication
"""

import asyncio
from uuid import uuid4

from agentic.communication.a2a_protocol import (
    A2AMessage,
    AgentCapabilityAdvertisement,
    AgentIdentifier,
    CommunicationContract,
    MessageRouter,
    MessageType,
    TaskDelegationRequest,
)
from agentic.observability.logger import AgenticLogger


async def example_basic_messaging():
    """Example of basic message exchange."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="basic_messaging")

    # Create agents
    agent1_id = uuid4()
    agent2_id = uuid4()

    # Create message
    message = A2AMessage(
        sender=AgentIdentifier(id=agent1_id, type="executor", name="Executor-1"),
        recipient=AgentIdentifier(id=agent2_id, type="analyzer", name="Analyzer-1"),
        message_type=MessageType.REQUEST,
        payload={"task": "analyze", "data": "sample data"},
    )

    logger.info("message_created", message_id=message.id, message_type=message.message_type)

    # Create response
    response = message.create_response(
        payload={"status": "completed", "result": "Analysis complete"}
    )

    logger.info(
        "response_created",
        response_id=response.id,
        in_reply_to=response.in_reply_to,
    )


async def example_capability_advertisement():
    """Example of capability advertisement and discovery."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="capability_advertisement")

    # Create capability advertisement
    agent_id = uuid4()
    advertisement = AgentCapabilityAdvertisement(
        agent_id=agent_id,
        agent_type="data_processor",
        capabilities=["data_analysis", "report_generation", "visualization"],
        supported_contracts=["data_processing_v1", "reporting_v1"],
        max_concurrent_tasks=5,
        average_response_time_ms=500.0,
        success_rate=0.98,
        availability=0.99,
    )

    logger.info(
        "capability_advertised",
        agent_id=agent_id,
        capabilities=advertisement.capabilities,
    )


async def example_task_delegation():
    """Example of task delegation."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="task_delegation")

    # Create delegation request
    delegation = TaskDelegationRequest(
        task_type="data_processing",
        task_description="Process customer data and generate insights",
        required_capabilities=["data_analysis", "machine_learning"],
        input_data={"dataset": "customers.csv", "model": "clustering"},
        priority="high",
    )

    logger.info(
        "delegation_created",
        task_id=delegation.task_id,
        required_capabilities=delegation.required_capabilities,
    )

    # Wrap in A2A message
    coordinator_id = uuid4()
    processor_id = uuid4()

    message = A2AMessage(
        sender=AgentIdentifier(id=coordinator_id, type="coordinator"),
        recipient=AgentIdentifier(id=processor_id, type="processor"),
        message_type=MessageType.DELEGATE,
        payload=delegation.model_dump(),
    )

    logger.info("delegation_message_sent", message_id=message.id)


async def example_contract_based_communication():
    """Example of contract-based communication."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="contract_based")

    # Define a communication contract
    contract = CommunicationContract(
        name="DataProcessingContract",
        description="Contract for data processing tasks",
        version="1.0",
        input_schema={
            "type": "object",
            "required": ["dataset", "operation"],
            "properties": {
                "dataset": {"type": "string"},
                "operation": {"type": "string"},
                "parameters": {"type": "object"},
            },
        },
        output_schema={
            "type": "object",
            "required": ["result", "status"],
            "properties": {
                "result": {"type": "object"},
                "status": {"type": "string"},
                "metrics": {"type": "object"},
            },
        },
        timeout_seconds=60,
        max_retries=3,
    )

    logger.info("contract_created", contract_id=contract.contract_id, name=contract.name)

    # Validate input
    valid_input = {"dataset": "sales.csv", "operation": "aggregate"}

    is_valid, error = contract.validate_input(valid_input)
    logger.info("input_validated", is_valid=is_valid, error=error)

    # Invalid input (missing required field)
    invalid_input = {"dataset": "sales.csv"}

    is_valid, error = contract.validate_input(invalid_input)
    logger.info("input_validated", is_valid=is_valid, error=error)


async def example_broadcast():
    """Example of broadcast messaging."""
    logger = AgenticLogger(__name__)
    logger.info("example_started", example="broadcast")

    # Setup router
    router = MessageRouter()

    # Subscribe agents to topic
    agent1_id = uuid4()
    agent2_id = uuid4()
    agent3_id = uuid4()

    router.subscribe(agent1_id, "system_alerts")
    router.subscribe(agent2_id, "system_alerts")
    router.subscribe(agent3_id, "system_alerts")

    logger.info("agents_subscribed", topic="system_alerts", count=3)

    # Broadcast message
    coordinator_id = uuid4()
    broadcast_msg = A2AMessage(
        sender=AgentIdentifier(id=coordinator_id, type="coordinator"),
        recipient=AgentIdentifier(
            id=uuid4(), type="broadcast"
        ),  # Dummy recipient for broadcast
        message_type=MessageType.BROADCAST,
        payload={"topic": "system_alerts", "alert": "System maintenance in 1 hour"},
    )

    logger.info("broadcast_sent", topic="system_alerts")


async def main():
    """Run all examples."""
    await example_basic_messaging()
    print("\n" + "=" * 60 + "\n")

    await example_capability_advertisement()
    print("\n" + "=" * 60 + "\n")

    await example_task_delegation()
    print("\n" + "=" * 60 + "\n")

    await example_contract_based_communication()
    print("\n" + "=" * 60 + "\n")

    await example_broadcast()


if __name__ == "__main__":
    asyncio.run(main())
