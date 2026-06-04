"""
Message Broker with advanced routing and delivery guarantees.

Provides:
- Multiple delivery modes (at-most-once, at-least-once, exactly-once)
- Message priority queues
- Message TTL and expiration
- Delivery retries with backoff
- Message ordering guarantees
"""

import asyncio
from collections import defaultdict
from datetime import datetime
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set
from uuid import UUID

from agentic.communication.a2a_protocol import A2AMessage, MessagePriority
from agentic.observability.logger import AgenticLogger
from agentic.recovery.retry_policy import RetryConfig, RetryPolicy


class DeliveryMode(str, Enum):
    """Message delivery modes."""

    AT_MOST_ONCE = "at_most_once"  # Fire and forget
    AT_LEAST_ONCE = "at_least_once"  # With retries
    EXACTLY_ONCE = "exactly_once"  # With deduplication


class MessageStatus(str, Enum):
    """Message delivery status."""

    PENDING = "pending"
    DELIVERED = "delivered"
    ACKNOWLEDGED = "acknowledged"
    FAILED = "failed"
    EXPIRED = "expired"


class MessageRecord:
    """Record of a message in the broker."""

    def __init__(
        self,
        message: A2AMessage,
        delivery_mode: DeliveryMode,
        retry_config: Optional[RetryConfig] = None,
    ):
        self.message = message
        self.delivery_mode = delivery_mode
        self.retry_config = retry_config or RetryConfig()
        self.status = MessageStatus.PENDING
        self.attempts = 0
        self.last_attempt: Optional[datetime] = None
        self.delivered_at: Optional[datetime] = None
        self.acknowledged_at: Optional[datetime] = None


class PriorityMessageQueue:
    """Priority-based message queue."""

    def __init__(self):
        self._queues: Dict[MessagePriority, asyncio.Queue] = {
            MessagePriority.CRITICAL: asyncio.Queue(),
            MessagePriority.HIGH: asyncio.Queue(),
            MessagePriority.MEDIUM: asyncio.Queue(),
            MessagePriority.LOW: asyncio.Queue(),
        }
        self._priority_order = [
            MessagePriority.CRITICAL,
            MessagePriority.HIGH,
            MessagePriority.MEDIUM,
            MessagePriority.LOW,
        ]

    async def enqueue(self, message: A2AMessage, priority: MessagePriority) -> None:
        """Add message to queue with priority."""
        await self._queues[priority].put(message)

    async def dequeue(self) -> Optional[A2AMessage]:
        """Remove and return highest priority message."""
        # Yield to event loop to make this a proper async coroutine
        await asyncio.sleep(0)

        # Try each priority level in order
        for priority in self._priority_order:
            queue = self._queues[priority]
            if not queue.empty():
                try:
                    # Use get_nowait to avoid blocking if queue becomes empty
                    return queue.get_nowait()
                except asyncio.QueueEmpty:
                    # Race condition: queue became empty after check
                    continue

        return None

    def size(self) -> int:
        """Get total queue size."""
        return sum(q.qsize() for q in self._queues.values())

    def size_by_priority(self, priority: MessagePriority) -> int:
        """Get queue size for a priority."""
        return self._queues[priority].qsize()


class MessageBroker:
    """
    Advanced message broker with delivery guarantees.

    Features:
    - Multiple delivery modes
    - Priority-based routing
    - Automatic retries
    - Message deduplication
    - TTL and expiration
    - Message ordering
    """

    def __init__(
        self,
        default_delivery_mode: DeliveryMode = DeliveryMode.AT_LEAST_ONCE,
        enable_deduplication: bool = True,
    ):
        self.logger = AgenticLogger(__name__)
        self.default_delivery_mode = default_delivery_mode
        self.enable_deduplication = enable_deduplication

        # Message queues per agent (priority-based)
        self._queues: Dict[UUID, PriorityMessageQueue] = {}

        # Message records for tracking
        self._message_records: Dict[UUID, MessageRecord] = {}

        # Deduplication cache (message ID -> delivery count)
        self._dedup_cache: Dict[UUID, int] = {}

        # Message handlers
        self._handlers: Dict[UUID, Callable] = {}

        # Background tasks
        self._delivery_tasks: Dict[UUID, asyncio.Task] = {}
        self._expiration_task: Optional[asyncio.Task] = None
        self._shutdown = False

    async def initialize(self) -> None:
        """Initialize the broker."""
        # Start expiration task
        self._expiration_task = asyncio.create_task(self._check_expirations())

        self.logger.info("message_broker_initialized")

    async def start(self) -> None:
        """Start the broker (alias for initialize)."""
        await self.initialize()

    async def shutdown(self) -> None:
        """Shutdown the broker."""
        self._shutdown = True

        # Cancel expiration task immediately
        if self._expiration_task and not self._expiration_task.done():
            self._expiration_task.cancel()

        # Cancel all delivery tasks immediately without waiting
        tasks_to_cancel = list(self._delivery_tasks.values())
        for task in tasks_to_cancel:
            if not task.done():
                task.cancel()

        # Give tasks a brief moment to respond to cancellation
        # Using wait() with very short timeout for immediate cleanup
        if tasks_to_cancel:
            try:
                await asyncio.wait(
                    tasks_to_cancel,
                    timeout=0.1,  # Very short timeout
                    return_when=asyncio.ALL_COMPLETED
                )
            except Exception as e:
                # Ignore all exceptions during forced shutdown
                self.logger.debug("message_broker_shutdown_exception", error=str(e))

        # Clear the tasks dict immediately
        self._delivery_tasks.clear()

        # Clear all broker state to help with cleanup
        self._queues.clear()
        self._handlers.clear()
        self._message_records.clear()
        self._dedup_cache.clear()

        self.logger.info("message_broker_shutdown")

    async def stop(self) -> None:
        """Stop the broker (alias for shutdown)."""
        await self.shutdown()

    def register_agent(
        self,
        agent_id: UUID,
        handler: Callable,
    ) -> None:
        """Register an agent with the broker."""
        # Create priority queue
        if agent_id not in self._queues:
            self._queues[agent_id] = PriorityMessageQueue()

        # Register handler
        self._handlers[agent_id] = handler

        # Start delivery task
        if agent_id not in self._delivery_tasks:
            task = asyncio.create_task(self._deliver_messages(agent_id))
            self._delivery_tasks[agent_id] = task

        self.logger.info("agent_registered_with_broker", agent_id=agent_id)

    async def register_consumer(self, agent_id: UUID, handler: Optional[Callable] = None) -> None:
        """
        Register a consumer (alias for register_agent for backward compatibility).

        Args:
            agent_id: Agent ID to register as consumer
            handler: Optional message handler (if not provided, uses default noop handler)
        """
        if handler is None:
            # Default noop handler
            async def noop_handler(msg):
                pass
            handler = noop_handler

        self.register_agent(agent_id, handler)

    async def publish(
        self,
        message: A2AMessage,
        delivery_mode: Optional[DeliveryMode] = None,
        retry_config: Optional[RetryConfig] = None,
    ) -> bool:
        """
        Publish a message to the broker.

        Args:
            message: Message to publish
            delivery_mode: Delivery mode (defaults to broker's default)
            retry_config: Retry configuration

        Returns:
            True if message was accepted
        """
        # Use default delivery mode if not specified
        delivery_mode = delivery_mode or self.default_delivery_mode

        # Check for duplicates (exactly-once)
        if delivery_mode == DeliveryMode.EXACTLY_ONCE and self.enable_deduplication:
            if message.id in self._dedup_cache:
                self.logger.info(
                    "duplicate_message_rejected",
                    message_id=message.id,
                )
                return False

        # Check if message is expired
        if message.is_expired():
            self.logger.warning(
                "expired_message_rejected",
                message_id=message.id,
            )
            return False

        # Create message record
        record = MessageRecord(
            message=message,
            delivery_mode=delivery_mode,
            retry_config=retry_config,
        )
        self._message_records[message.id] = record

        # Add to dedup cache
        if delivery_mode == DeliveryMode.EXACTLY_ONCE and self.enable_deduplication:
            self._dedup_cache[message.id] = 1

        # Get priority
        priority = message.metadata.priority

        # Enqueue message
        recipient_id = message.recipient.id
        if recipient_id not in self._queues:
            self.logger.warning(
                "recipient_not_registered",
                recipient_id=recipient_id,
            )
            record.status = MessageStatus.FAILED
            return False

        await self._queues[recipient_id].enqueue(message, priority)

        self.logger.info(
            "message_published",
            message_id=message.id,
            recipient=recipient_id,
            priority=priority.value,
            delivery_mode=delivery_mode.value,
        )

        return True

    async def _deliver_messages(self, agent_id: UUID) -> None:
        """Background task to deliver messages to an agent."""
        handler = self._handlers.get(agent_id)
        queue = self._queues.get(agent_id)

        if not handler or not queue:
            return

        while not self._shutdown:
            try:
                # Get next message (shorter timeout for faster shutdown response)
                message = await asyncio.wait_for(queue.dequeue(), timeout=0.5)

                if not message:
                    continue

                # Get message record
                record = self._message_records.get(message.id)
                if not record:
                    continue

                # Attempt delivery
                success = await self._attempt_delivery(
                    agent_id,
                    message,
                    handler,
                    record,
                )

                if success:
                    record.status = MessageStatus.DELIVERED
                    record.delivered_at = datetime.utcnow()
                else:
                    # Check if should retry
                    if record.delivery_mode == DeliveryMode.AT_MOST_ONCE:
                        # No retry, mark as failed
                        record.status = MessageStatus.FAILED
                    elif record.attempts >= record.retry_config.max_attempts:
                        # Max retries reached
                        record.status = MessageStatus.FAILED
                    else:
                        # Retry
                        await self._schedule_retry(message, record)

            except asyncio.TimeoutError:
                # Check shutdown flag after timeout to exit quickly
                if self._shutdown:
                    break
                continue
            except asyncio.CancelledError:
                # Exit immediately on cancellation
                break
            except Exception as e:
                self.logger.error(
                    "delivery_task_error",
                    agent_id=agent_id,
                    error=str(e),
                )

    async def _attempt_delivery(
        self,
        agent_id: UUID,
        message: A2AMessage,
        handler: Callable,
        record: MessageRecord,
    ) -> bool:
        """Attempt to deliver a message."""
        record.attempts += 1
        record.last_attempt = datetime.utcnow()

        try:
            # Call handler
            await handler(message)

            self.logger.info(
                "message_delivered",
                message_id=message.id,
                agent_id=agent_id,
                attempts=record.attempts,
            )

            return True

        except Exception as e:
            self.logger.error(
                "message_delivery_failed",
                message_id=message.id,
                agent_id=agent_id,
                attempt=record.attempts,
                error=str(e),
            )

            return False

    async def _schedule_retry(
        self,
        message: A2AMessage,
        record: MessageRecord,
    ) -> None:
        """Schedule a retry for a failed delivery."""
        retry_policy = RetryPolicy(record.retry_config)
        delay = retry_policy.calculate_delay(record.attempts)

        self.logger.info(
            "scheduling_retry",
            message_id=message.id,
            attempt=record.attempts,
            delay_seconds=delay,
        )

        # Wait for delay
        await asyncio.sleep(delay)

        # Re-enqueue message
        recipient_id = message.recipient.id
        if recipient_id in self._queues:
            priority = message.metadata.priority
            await self._queues[recipient_id].enqueue(message, priority)

    async def _check_expirations(self) -> None:
        """Background task to check for expired messages."""
        while not self._shutdown:
            try:
                # Use shorter sleep intervals for faster shutdown response
                await asyncio.sleep(1)  # Check every 1 second

                # Skip processing if shutting down
                if self._shutdown:
                    break

                now = datetime.utcnow()
                expired = []

                for message_id, record in self._message_records.items():
                    if record.status == MessageStatus.PENDING:
                        if record.message.expires_at and now > record.message.expires_at:
                            record.status = MessageStatus.EXPIRED
                            expired.append(message_id)

                if expired:
                    self.logger.info(
                        "messages_expired",
                        count=len(expired),
                    )

            except asyncio.CancelledError:
                # Exit immediately on cancellation
                break
            except Exception as e:
                self.logger.error(
                    "expiration_check_error",
                    error=str(e),
                )

    def acknowledge(self, message_id: UUID) -> bool:
        """Acknowledge message receipt."""
        record = self._message_records.get(message_id)
        if not record:
            return False

        record.status = MessageStatus.ACKNOWLEDGED
        record.acknowledged_at = datetime.utcnow()

        self.logger.info(
            "message_acknowledged",
            message_id=message_id,
        )

        return True

    def get_message_status(self, message_id: UUID) -> Optional[MessageStatus]:
        """Get status of a message."""
        record = self._message_records.get(message_id)
        return record.status if record else None

    async def consume(
        self,
        agent_id: UUID,
        max_messages: Optional[int] = None,
        timeout: float = 0.1,
    ) -> List[A2AMessage]:
        """
        Consume messages from an agent's queue.

        This is primarily for testing purposes. In production, messages are
        delivered automatically via registered handlers.

        Args:
            agent_id: Agent ID to consume messages for
            max_messages: Maximum number of messages to consume (None = all available)
            timeout: Timeout in seconds for waiting for messages

        Returns:
            List of consumed messages
        """
        queue = self._queues.get(agent_id)
        if not queue:
            return []

        messages = []
        count = 0

        while True:
            # Check if we've reached max_messages
            if max_messages is not None and count >= max_messages:
                break

            # Check if queue is empty
            if queue.size() == 0:
                break

            try:
                # Try to dequeue a message
                message = await asyncio.wait_for(queue.dequeue(), timeout=timeout)
                if message:
                    # Check if message is expired
                    if message.is_expired():
                        # Mark as expired in record
                        record = self._message_records.get(message.id)
                        if record:
                            record.status = MessageStatus.EXPIRED
                        # Add expired flag to metadata using setattr for Pydantic compatibility
                        setattr(message.metadata, "expired", True)

                    messages.append(message)
                    count += 1
                else:
                    break
            except asyncio.TimeoutError:
                break

        return messages

    def get_statistics(self) -> Dict[str, Any]:
        """Get broker statistics."""
        status_counts = defaultdict(int)
        for record in self._message_records.values():
            status_counts[record.status.value] += 1

        priority_counts = defaultdict(int)
        for queue in self._queues.values():
            for priority in MessagePriority:
                priority_counts[priority.value] += queue.size_by_priority(priority)

        return {
            "registered_agents": len(self._queues),
            "total_messages": len(self._message_records),
            "status_breakdown": dict(status_counts),
            "priority_breakdown": dict(priority_counts),
            "dedup_cache_size": len(self._dedup_cache),
        }
