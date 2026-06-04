"""
Message Bus for inter-agent communication.

Provides:
- Centralized message routing
- Pub/Sub messaging
- Message queuing
- Delivery guarantees
- Dead letter queue
"""

import asyncio
from collections import defaultdict
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Set
from uuid import UUID, uuid4

from agentic.communication.a2a_protocol import (
    A2AMessage,
    DeadLetterMessage,
    MessageDeliveryReceipt,
    MessageType,
)
from agentic.observability.logger import AgenticLogger
from agentic.observability.metrics import get_metrics


class MessageQueue:
    """FIFO message queue for an agent."""

    def __init__(self, max_size: int = 1000):
        self.max_size = max_size
        self._queue: asyncio.Queue = asyncio.Queue(maxsize=max_size)
        self._pending: Dict[UUID, A2AMessage] = {}

    async def enqueue(self, message: A2AMessage) -> bool:
        """Add message to queue."""
        try:
            await self._queue.put(message)
            self._pending[message.id] = message
            return True
        except asyncio.QueueFull:
            return False

    async def dequeue(self, timeout: Optional[float] = None) -> Optional[A2AMessage]:
        """Remove and return message from queue."""
        try:
            if timeout:
                message = await asyncio.wait_for(self._queue.get(), timeout=timeout)
            else:
                message = await self._queue.get()
            return message
        except asyncio.TimeoutError:
            return None

    def acknowledge(self, message_id: UUID) -> bool:
        """Acknowledge message receipt."""
        if message_id in self._pending:
            del self._pending[message_id]
            return True
        return False

    def size(self) -> int:
        """Get queue size."""
        return self._queue.qsize()

    def is_full(self) -> bool:
        """Check if queue is full."""
        return self._queue.full()

    def pending_count(self) -> int:
        """Get count of pending (unacknowledged) messages."""
        return len(self._pending)


class MessageBus:
    """
    Central message bus for inter-agent communication.

    Features:
    - Point-to-point messaging
    - Pub/Sub messaging
    - Message queuing
    - Delivery tracking
    - Dead letter queue
    - Message persistence
    """

    def __init__(
        self,
        enable_persistence: bool = False,
        enable_dlq: bool = True,
        max_queue_size: int = 1000,
    ):
        self.logger = AgenticLogger(__name__)
        self.metrics = get_metrics()

        self.enable_persistence = enable_persistence
        self.enable_dlq = enable_dlq
        self.max_queue_size = max_queue_size

        # Agent queues
        self._queues: Dict[UUID, MessageQueue] = {}

        # Pub/Sub subscriptions
        self._subscriptions: Dict[str, Set[UUID]] = defaultdict(set)

        # Message handlers
        self._handlers: Dict[UUID, Callable] = {}

        # Delivery tracking
        self._delivery_receipts: Dict[UUID, MessageDeliveryReceipt] = {}

        # Dead letter queue
        self._dead_letter_queue: List[DeadLetterMessage] = []

        # Message persistence (in-memory for now)
        self._message_store: Dict[UUID, A2AMessage] = {}

        # Background tasks
        self._processing_tasks: Dict[UUID, asyncio.Task] = {}
        self._shutdown = False

    async def initialize(self) -> None:
        """Initialize the message bus."""
        self.logger.info("message_bus_initialized")

    async def shutdown(self) -> None:
        """Shutdown the message bus."""
        self._shutdown = True

        # Cancel all processing tasks
        for task in self._processing_tasks.values():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

        self.logger.info("message_bus_shutdown")

    def register_agent(
        self,
        agent_id: UUID,
        handler: Optional[Callable] = None,
    ) -> None:
        """
        Register an agent with the message bus.

        Args:
            agent_id: Agent ID
            handler: Optional message handler function
        """
        # Create queue for agent
        if agent_id not in self._queues:
            self._queues[agent_id] = MessageQueue(max_size=self.max_queue_size)

        # Register handler
        if handler:
            self._handlers[agent_id] = handler

            # Start processing task
            if agent_id not in self._processing_tasks:
                task = asyncio.create_task(self._process_messages(agent_id))
                self._processing_tasks[agent_id] = task

        self.logger.info("agent_registered", agent_id=agent_id)

    def unregister_agent(self, agent_id: UUID) -> None:
        """Unregister an agent."""
        # Cancel processing task
        if agent_id in self._processing_tasks:
            self._processing_tasks[agent_id].cancel()
            del self._processing_tasks[agent_id]

        # Remove from queues
        if agent_id in self._queues:
            del self._queues[agent_id]

        # Remove handler
        if agent_id in self._handlers:
            del self._handlers[agent_id]

        # Remove from subscriptions
        for subscribers in self._subscriptions.values():
            subscribers.discard(agent_id)

        self.logger.info("agent_unregistered", agent_id=agent_id)

    def is_agent_registered(self, agent_id: UUID) -> bool:
        """Check if an agent is registered with the message bus."""
        return agent_id in self._queues

    async def receive_messages(
        self,
        agent_id: UUID,
        max_messages: int = 10,
        timeout: Optional[float] = None,
    ) -> List[A2AMessage]:
        """
        Receive multiple messages for an agent.

        Args:
            agent_id: Agent ID
            max_messages: Maximum number of messages to receive
            timeout: Optional timeout per message

        Returns:
            List of received messages
        """
        messages = []
        if agent_id not in self._queues:
            return messages

        queue = self._queues[agent_id]
        for _ in range(max_messages):
            try:
                message = await queue.dequeue(timeout=timeout or 0.1)
                if message:
                    messages.append(message)
                else:
                    break
            except asyncio.TimeoutError:
                break

        return messages

    async def send_message(
        self,
        message: A2AMessage,
        require_ack: bool = False,
    ) -> bool:
        """
        Send a message through the bus.

        Args:
            message: Message to send
            require_ack: Whether to require acknowledgment

        Returns:
            True if message was queued successfully
        """
        start_time = datetime.utcnow()

        # Persist message if enabled
        if self.enable_persistence:
            self._message_store[message.id] = message

        # Handle different message types
        if message.message_type == MessageType.BROADCAST:
            return await self._broadcast_message(message)
        else:
            return await self._route_message(message, require_ack, start_time)

    async def _route_message(
        self,
        message: A2AMessage,
        require_ack: bool,
        start_time: datetime,
    ) -> bool:
        """Route point-to-point message."""
        recipient_id = message.recipient.id

        # Check if recipient is registered
        if recipient_id not in self._queues:
            self.logger.warning(
                "recipient_not_found",
                recipient_id=recipient_id,
                message_id=message.id,
            )

            # Add to dead letter queue
            if self.enable_dlq:
                await self._add_to_dlq(
                    message,
                    f"Recipient {recipient_id} not found",
                )

            return False

        # Check if queue is full
        queue = self._queues[recipient_id]
        if queue.is_full():
            self.logger.warning(
                "queue_full",
                recipient_id=recipient_id,
                message_id=message.id,
            )

            # Add to dead letter queue
            if self.enable_dlq:
                await self._add_to_dlq(
                    message,
                    f"Queue full for recipient {recipient_id}",
                )

            return False

        # Enqueue message
        success = await queue.enqueue(message)

        if success:
            # Record delivery
            delivery_time = (datetime.utcnow() - start_time).total_seconds() * 1000
            receipt = MessageDeliveryReceipt(
                message_id=message.id,
                delivered_to=recipient_id,
                delivery_time_ms=delivery_time,
                acknowledged=False,
            )
            self._delivery_receipts[message.id] = receipt

            # Record metrics
            self.metrics.record_message_sent(
                sender_type=message.sender.type,
                recipient_type=message.recipient.type,
                message_type=message.message_type.value,
                size_bytes=len(str(message.model_dump())),
            )

            self.logger.info(
                "message_routed",
                message_id=message.id,
                sender=message.sender.id,
                recipient=recipient_id,
            )

        return success

    async def _broadcast_message(self, message: A2AMessage) -> bool:
        """Broadcast message to all subscribers."""
        # Check metadata extra fields, then tags, then payload, then default
        topic = (
            getattr(message.metadata, "topic", None)
            or message.metadata.tags.get("topic")
            or message.payload.get("topic", "default")
        )

        # Get subscribers
        subscribers = self._subscriptions.get(topic, set())

        if not subscribers:
            self.logger.warning(
                "no_subscribers",
                topic=topic,
                message_id=message.id,
            )
            return False

        # Send to all subscribers
        success_count = 0
        for subscriber_id in subscribers:
            # Create copy for each subscriber
            subscriber_message = message.model_copy(deep=True)
            subscriber_message.recipient.id = subscriber_id

            if await self._route_message(
                subscriber_message,
                require_ack=False,
                start_time=datetime.utcnow(),
            ):
                success_count += 1

        self.logger.info(
            "message_broadcast",
            message_id=message.id,
            topic=topic,
            subscribers=len(subscribers),
            successful=success_count,
        )

        return success_count > 0

    async def receive_message(
        self,
        agent_id: UUID,
        timeout: Optional[float] = None,
    ) -> Optional[A2AMessage]:
        """
        Receive a message for an agent.

        Args:
            agent_id: Agent ID
            timeout: Optional timeout in seconds

        Returns:
            Message if available
        """
        queue = self._queues.get(agent_id)
        if not queue:
            return None

        message = await queue.dequeue(timeout=timeout)

        if message:
            self.logger.info(
                "message_received",
                agent_id=agent_id,
                message_id=message.id,
            )

        return message

    async def acknowledge_message(
        self,
        agent_id: UUID,
        message_id: UUID,
    ) -> bool:
        """Acknowledge message receipt."""
        queue = self._queues.get(agent_id)
        if not queue:
            return False

        # Acknowledge in queue
        acked = queue.acknowledge(message_id)

        # Update delivery receipt
        if message_id in self._delivery_receipts:
            receipt = self._delivery_receipts[message_id]
            receipt.acknowledged = True
            receipt.acknowledged_at = datetime.utcnow()

        if acked:
            self.logger.info(
                "message_acknowledged",
                agent_id=agent_id,
                message_id=message_id,
            )

        return acked

    def subscribe(self, agent_id: UUID, topic: str) -> None:
        """Subscribe an agent to a topic."""
        self._subscriptions[topic].add(agent_id)

        self.logger.info(
            "agent_subscribed",
            agent_id=agent_id,
            topic=topic,
        )

    def unsubscribe(self, agent_id: UUID, topic: str) -> None:
        """Unsubscribe an agent from a topic."""
        if topic in self._subscriptions:
            self._subscriptions[topic].discard(agent_id)

            self.logger.info(
                "agent_unsubscribed",
                agent_id=agent_id,
                topic=topic,
            )

    async def _process_messages(self, agent_id: UUID) -> None:
        """Background task to process messages for an agent."""
        handler = self._handlers.get(agent_id)
        if not handler:
            return

        while not self._shutdown:
            try:
                # Receive message with timeout
                message = await self.receive_message(agent_id, timeout=1.0)

                if message:
                    # Call handler
                    try:
                        await handler(message)

                        # Auto-acknowledge if required
                        if message.metadata.requires_ack:
                            await self.acknowledge_message(agent_id, message.id)

                    except Exception as e:
                        self.logger.error(
                            "message_handler_error",
                            agent_id=agent_id,
                            message_id=message.id,
                            error=str(e),
                        )

                        # Add to dead letter queue
                        if self.enable_dlq:
                            await self._add_to_dlq(
                                message,
                                f"Handler error: {str(e)}",
                            )

            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.logger.error(
                    "message_processing_error",
                    agent_id=agent_id,
                    error=str(e),
                )

    async def _add_to_dlq(
        self,
        message: A2AMessage,
        reason: str,
    ) -> None:
        """Add message to dead letter queue."""
        dlq_message = DeadLetterMessage(
            original_message=message,
            failure_reason=reason,
        )

        self._dead_letter_queue.append(dlq_message)

        self.logger.warning(
            "message_added_to_dlq",
            message_id=message.id,
            reason=reason,
        )

    def get_dead_letter_queue(self) -> List[DeadLetterMessage]:
        """Get all messages in dead letter queue."""
        return self._dead_letter_queue.copy()

    def retry_dlq_message(self, index: int) -> bool:
        """Retry a message from dead letter queue."""
        if 0 <= index < len(self._dead_letter_queue):
            dlq_message = self._dead_letter_queue[index]

            # Increment retry count
            dlq_message.retry_count += 1

            # Send message again
            asyncio.create_task(self.send_message(dlq_message.original_message))

            # Remove from DLQ if successful
            self._dead_letter_queue.pop(index)

            self.logger.info(
                "dlq_message_retried",
                message_id=dlq_message.original_message.id,
                retry_count=dlq_message.retry_count,
            )

            return True

        return False

    def get_queue_status(self, agent_id: UUID) -> Optional[Dict[str, Any]]:
        """Get queue status for an agent."""
        queue = self._queues.get(agent_id)
        if not queue:
            return None

        return {
            "agent_id": str(agent_id),
            "queue_size": queue.size(),
            "is_full": queue.is_full(),
            "max_size": queue.max_size,
            "pending_count": queue.pending_count(),
        }

    def get_statistics(self) -> Dict[str, Any]:
        """Get message bus statistics."""
        total_queued = sum(q.size() for q in self._queues.values())
        total_pending = sum(q.pending_count() for q in self._queues.values())

        return {
            "registered_agents": len(self._queues),
            "total_queued_messages": total_queued,
            "total_pending_messages": total_pending,
            "dead_letter_queue_size": len(self._dead_letter_queue),
            "active_subscriptions": sum(
                len(subs) for subs in self._subscriptions.values()
            ),
            "topics": list(self._subscriptions.keys()),
            "delivery_receipts": len(self._delivery_receipts),
        }


# Global message bus instance
_global_message_bus: Optional[MessageBus] = None


def get_message_bus() -> MessageBus:
    """Get the global message bus instance."""
    global _global_message_bus
    if _global_message_bus is None:
        _global_message_bus = MessageBus()
    return _global_message_bus
