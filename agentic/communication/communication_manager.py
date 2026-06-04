"""
Communication Manager integrating all communication components.

Provides:
- Unified communication interface
- Message bus integration
- Message broker integration
- A2A protocol validation
- Communication monitoring
"""

from typing import Any, Callable, Dict, List, Optional, Union
from uuid import UUID, uuid4

from agentic.communication.a2a_protocol import (
    A2AMessage,
    AgentCapabilityAdvertisement,
    AgentIdentifier,
    CommunicationContract,
    MessageRouter,
    MessageType,
    TaskDelegationRequest,
)
from agentic.communication.message_broker import DeliveryMode, MessageBroker
from agentic.communication.message_bus import MessageBus
from agentic.observability.logger import AgenticLogger
from agentic.observability.metrics import get_metrics
from agentic.recovery.retry_policy import RetryConfig


class CommunicationManager:
    """
    Unified communication manager for inter-agent communication.

    Features:
    - Message routing and delivery
    - Pub/Sub messaging
    - Delivery guarantees
    - Protocol validation
    - Communication monitoring
    """

    def __init__(
        self,
        use_broker: bool = True,
        default_delivery_mode: DeliveryMode = DeliveryMode.AT_LEAST_ONCE,
    ):
        self.logger = AgenticLogger(__name__)
        self.metrics = get_metrics()

        # Communication components
        self.message_bus = MessageBus()
        self.message_router = MessageRouter()

        # Optional broker for advanced features
        self.use_broker = use_broker
        if use_broker:
            self.message_broker = MessageBroker(
                default_delivery_mode=default_delivery_mode
            )
        else:
            self.message_broker = None

        # Capability advertisements
        self._capabilities: Dict[UUID, AgentCapabilityAdvertisement] = {}

        # Contracts
        self._contracts: Dict[str, CommunicationContract] = {}

    async def initialize(self) -> None:
        """Initialize communication manager."""
        await self.message_bus.initialize()

        if self.message_broker:
            await self.message_broker.initialize()

        self.logger.info("communication_manager_initialized")

    async def shutdown(self) -> None:
        """Shutdown communication manager."""
        await self.message_bus.shutdown()

        if self.message_broker:
            await self.message_broker.shutdown()

        self.logger.info("communication_manager_shutdown")

    async def start(self) -> None:
        """Start the communication manager (alias for initialize)."""
        await self.initialize()

    async def stop(self) -> None:
        """Stop the communication manager (alias for shutdown)."""
        await self.shutdown()

    async def register_agent(
        self,
        agent_id: UUID,
        agent_type: str,
        handler: Callable,
        capabilities: Optional[List[str]] = None,
    ) -> None:
        """
        Register an agent with the communication system.

        Args:
            agent_id: Agent ID
            agent_type: Agent type
            handler: Message handler function
            capabilities: Optional list of capabilities
        """
        # Register with message bus
        self.message_bus.register_agent(agent_id, handler)

        # Register with router (with proper parameters)
        await self.message_router.register_agent(
            agent_id=agent_id,
            agent_type=agent_type,
            capabilities=capabilities,
            handler=handler,
        )

        # Register with broker if enabled
        if self.message_broker:
            self.message_broker.register_agent(agent_id, handler)

        # Register capabilities if provided
        if capabilities:
            self.advertise_capabilities(
                agent_id=agent_id,
                agent_type=agent_type,
                capabilities=capabilities,
            )

        self.logger.info(
            "agent_registered_with_comms",
            agent_id=agent_id,
            agent_type=agent_type,
        )

    async def unregister_agent(self, agent_id: UUID) -> None:
        """Unregister an agent."""
        self.message_bus.unregister_agent(agent_id)

        # unregister_agent on the a2a_protocol router is sync
        self.message_router.unregister_agent(agent_id)

        if agent_id in self._capabilities:
            del self._capabilities[agent_id]

        self.logger.info("agent_unregistered_from_comms", agent_id=agent_id)

    async def send_message(
        self,
        message: Optional[A2AMessage] = None,
        delivery_mode: Optional[DeliveryMode] = None,
        retry_config: Optional[RetryConfig] = None,
        validate: bool = True,
        # Individual parameters for constructing message
        sender_id: Optional[UUID] = None,
        sender_type: Optional[str] = None,
        recipient_id: Optional[UUID] = None,
        recipient_type: Optional[str] = None,
        message_type: Optional[MessageType] = None,
        payload: Optional[Dict[str, Any]] = None,
        conversation_id: Optional[UUID] = None,
        **kwargs
    ) -> bool:
        """
        Send a message to another agent.

        Can be called with either:
        - An A2AMessage object: send_message(message=msg)
        - Individual parameters: send_message(sender_id=..., recipient_id=..., message_type=..., payload=...)

        Args:
            message: Message to send
            delivery_mode: Delivery mode (if using broker)
            retry_config: Retry configuration (if using broker)
            validate: Whether to validate message
            sender_id: Sender agent ID (for parameter-based call)
            sender_type: Sender agent type (for parameter-based call)
            recipient_id: Recipient agent ID (for parameter-based call)
            recipient_type: Recipient agent type (for parameter-based call)
            message_type: Message type (for parameter-based call)
            payload: Message payload (for parameter-based call)
            conversation_id: Conversation ID (for parameter-based call)

        Returns:
            True if message was sent successfully
        """
        # If message not provided, construct from individual parameters
        if message is None:
            if not all([sender_id, sender_type, recipient_id, recipient_type, message_type]):
                raise ValueError("Must provide either message or all required parameters")

            message = A2AMessage(
                sender=AgentIdentifier(id=sender_id, type=sender_type),
                recipient=AgentIdentifier(id=recipient_id, type=recipient_type),
                message_type=message_type,
                payload=payload or {},
                conversation_id=conversation_id or uuid4(),
            )

        # Validate message if requested
        if validate:
            from agentic.communication.a2a_protocol import A2AProtocolValidator

            is_valid, error = A2AProtocolValidator.validate_message(message)
            if not is_valid:
                self.logger.error(
                    "invalid_message",
                    message_id=message.id,
                    error=error,
                )
                return False

        # Send via broker or bus
        if self.use_broker and self.message_broker:
            success = await self.message_broker.publish(
                message=message,
                delivery_mode=delivery_mode,
                retry_config=retry_config,
            )
        else:
            success = await self.message_bus.send_message(
                message=message,
                require_ack=message.metadata.requires_ack,
            )

        if success:
            self.logger.info(
                "message_sent",
                message_id=message.id,
                sender=message.sender.id,
                recipient=message.recipient.id,
                type=message.message_type.value,
            )

        return success

    async def send_request(
        self,
        sender_id: UUID,
        sender_type: str,
        recipient_id: UUID,
        recipient_type: str,
        payload: Dict[str, Any],
        conversation_id: Optional[UUID] = None,
    ) -> bool:
        """Send a REQUEST message."""
        message = A2AMessage(
            sender=AgentIdentifier(id=sender_id, type=sender_type),
            recipient=AgentIdentifier(id=recipient_id, type=recipient_type),
            message_type=MessageType.REQUEST,
            payload=payload,
            conversation_id=conversation_id or uuid4(),
        )

        return await self.send_message(message)

    async def send_response(
        self,
        sender_id: UUID,
        sender_type: str,
        recipient_id: UUID,
        recipient_type: str,
        payload: Dict[str, Any],
        in_reply_to: UUID,
        conversation_id: UUID,
    ) -> bool:
        """Send a RESPONSE message."""
        message = A2AMessage(
            sender=AgentIdentifier(id=sender_id, type=sender_type),
            recipient=AgentIdentifier(id=recipient_id, type=recipient_type),
            message_type=MessageType.RESPONSE,
            payload=payload,
            in_reply_to=in_reply_to,
            conversation_id=conversation_id,
        )

        return await self.send_message(message)

    async def broadcast(
        self,
        sender_id: UUID,
        sender_type: str,
        topic: str,
        payload: Dict[str, Any],
    ) -> bool:
        """Broadcast a message to all subscribers of a topic."""
        # Create broadcast message
        message = A2AMessage(
            sender=AgentIdentifier(id=sender_id, type=sender_type),
            recipient=AgentIdentifier(id=UUID(int=0), type="broadcast"),
            message_type=MessageType.BROADCAST,
            payload={"topic": topic, **payload},
        )

        return await self.send_message(message)

    def subscribe(self, agent_id: UUID, topic: str) -> None:
        """Subscribe an agent to a topic."""
        self.message_bus.subscribe(agent_id, topic)
        self.message_router.subscribe(agent_id, topic)

        self.logger.info(
            "agent_subscribed_to_topic",
            agent_id=agent_id,
            topic=topic,
        )

    def unsubscribe(self, agent_id: UUID, topic: str) -> None:
        """Unsubscribe an agent from a topic."""
        self.message_bus.unsubscribe(agent_id, topic)
        self.message_router.unsubscribe(agent_id, topic)

        self.logger.info(
            "agent_unsubscribed_from_topic",
            agent_id=agent_id,
            topic=topic,
        )

    def advertise_capabilities(
        self,
        agent_id: UUID,
        agent_type: str,
        capabilities: List[str],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Advertise agent capabilities."""
        advertisement = AgentCapabilityAdvertisement(
            agent_id=agent_id,
            agent_type=agent_type,
            capabilities=capabilities,
            metadata=metadata or {},
        )

        self._capabilities[agent_id] = advertisement

        self.logger.info(
            "capabilities_advertised",
            agent_id=agent_id,
            capabilities=capabilities,
        )

    def discover_agents(
        self,
        required_capabilities: Optional[List[str]] = None,
        agent_type: Optional[str] = None,
    ) -> List[AgentCapabilityAdvertisement]:
        """Discover agents by capabilities."""
        results = []

        for advertisement in self._capabilities.values():
            # Filter by type
            if agent_type and advertisement.agent_type != agent_type:
                continue

            # Filter by capabilities
            if required_capabilities:
                has_all = all(
                    cap in advertisement.capabilities
                    for cap in required_capabilities
                )
                if not has_all:
                    continue

            results.append(advertisement)

        return results

    def register_contract(
        self,
        contract: CommunicationContract,
    ) -> None:
        """Register a communication contract."""
        self._contracts[contract.name] = contract

        self.logger.info(
            "contract_registered",
            contract_name=contract.name,
            version=contract.version,
        )

    def get_contract(self, name: str) -> Optional[CommunicationContract]:
        """Get a communication contract by name."""
        return self._contracts.get(name)

    async def delegate_task(
        self,
        sender_id: UUID,
        sender_type: str,
        task: Union[TaskDelegationRequest, Dict[str, Any]],
    ) -> bool:
        """Delegate a task to suitable agents."""
        # Convert dict to TaskDelegationRequest if needed
        if isinstance(task, dict):
            # Handle simple dict format
            task_obj = TaskDelegationRequest(
                task_type=task.get("action", "unknown"),
                task_description=task.get("description", "Task delegation"),
                required_capabilities=task.get("required_capabilities", []),
                input_data=task,
            )
        else:
            task_obj = task

        # Find suitable agents
        candidates = self.discover_agents(
            required_capabilities=task_obj.required_capabilities
        )

        if not candidates:
            self.logger.warning(
                "no_suitable_agents_found",
                task_id=task_obj.task_id,
                required_capabilities=task_obj.required_capabilities,
            )
            return False

        # Select best candidate (simple: first one)
        selected = candidates[0]

        # Send delegation message
        message = A2AMessage(
            sender=AgentIdentifier(id=sender_id, type=sender_type),
            recipient=AgentIdentifier(
                id=selected.agent_id,
                type=selected.agent_type,
            ),
            message_type=MessageType.DELEGATE,
            payload=task_obj.model_dump(),
        )

        success = await self.send_message(message)

        if success:
            self.logger.info(
                "task_delegated",
                task_id=task_obj.task_id,
                delegated_to=selected.agent_id,
            )

        return success

    def get_statistics(self) -> Dict[str, Any]:
        """Get communication statistics."""
        stats = {
            "message_bus": self.message_bus.get_statistics(),
            "advertised_agents": len(self._capabilities),
            "registered_contracts": len(self._contracts),
        }

        if self.message_broker:
            stats["message_broker"] = self.message_broker.get_statistics()

        return stats

    def get_dead_letter_queue(self) -> List[Any]:
        """Get messages in dead letter queue."""
        return self.message_bus.get_dead_letter_queue()

    def retry_dlq_message(self, index: int) -> bool:
        """Retry a message from dead letter queue."""
        return self.message_bus.retry_dlq_message(index)


# Global communication manager instance
_global_comm_manager: Optional[CommunicationManager] = None


def get_communication_manager() -> CommunicationManager:
    """Get the global communication manager instance."""
    global _global_comm_manager
    if _global_comm_manager is None:
        _global_comm_manager = CommunicationManager()
    return _global_comm_manager
