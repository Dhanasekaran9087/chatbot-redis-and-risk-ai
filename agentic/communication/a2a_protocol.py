"""
A2A (Agent-to-Agent) Protocol Implementation.

Provides standardized communication between agents with:
- Message schema validation
- Delivery guarantees
- Contract-based communication
- Dead letter queue
"""

from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from pydantic import BaseModel, Field, field_validator


class MessageType(str, Enum):
    """Standard A2A message types."""

    REQUEST = "REQUEST"
    RESPONSE = "RESPONSE"
    INFORM = "INFORM"
    DELEGATE = "DELEGATE"
    BROADCAST = "BROADCAST"
    QUERY = "QUERY"
    SUBSCRIBE = "SUBSCRIBE"
    UNSUBSCRIBE = "UNSUBSCRIBE"


class MessagePriority(str, Enum):
    """Message priority levels."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class SecurityLevel(str, Enum):
    """Message security levels."""

    PUBLIC = "public"
    PRIVATE = "private"
    SECRET = "secret"


class AgentIdentifier(BaseModel):
    """Agent identifier in A2A messages."""

    id: UUID
    type: str
    name: Optional[str] = None


class MessageMetadata(BaseModel):
    """Message metadata."""

    model_config = {"extra": "allow"}

    priority: MessagePriority = Field(default=MessagePriority.MEDIUM)
    ttl: int = Field(default=3600, description="Time to live in seconds")
    requires_ack: bool = Field(default=False)
    security_level: SecurityLevel = Field(default=SecurityLevel.PRIVATE)
    encryption_enabled: bool = Field(default=False)
    compression_enabled: bool = Field(default=False)
    max_retries: int = Field(default=3)
    timeout_seconds: int = Field(default=30)
    tags: Dict[str, str] = Field(default_factory=dict)


class A2AMessage(BaseModel):
    """
    Standard A2A protocol message.

    This is the core message format for all inter-agent communication.
    """

    # Message identification
    id: UUID = Field(default_factory=uuid4)
    version: str = Field(default="1.0")

    # Routing
    sender: AgentIdentifier
    recipient: AgentIdentifier
    reply_to: Optional[AgentIdentifier] = None

    # Message type and content
    message_type: MessageType
    payload: Dict[str, Any]

    # Conversation tracking
    conversation_id: UUID = Field(default_factory=uuid4)
    correlation_id: Optional[UUID] = None  # For request-response correlation
    in_reply_to: Optional[UUID] = None  # Message ID this is replying to

    # Timestamps
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    expires_at: Optional[datetime] = None

    # Metadata
    metadata: MessageMetadata = Field(default_factory=MessageMetadata)

    # Contract validation
    contract: Optional[Dict[str, Any]] = None  # Pre/post conditions

    @field_validator("expires_at", mode="before")
    @classmethod
    def set_expires_at(cls, v: Optional[datetime], info: Any) -> datetime:
        """Set expiration time based on TTL if not provided."""
        if v is None and "metadata" in info.data:
            ttl = info.data["metadata"].ttl
            return datetime.utcnow() + timedelta(seconds=ttl)
        return v or datetime.utcnow() + timedelta(hours=1)

    @property
    def message_id(self) -> UUID:
        """Alias for id for backward compatibility."""
        return self.id

    def is_expired(self) -> bool:
        """Check if message has expired."""
        if self.expires_at is None:
            return False
        return datetime.utcnow() > self.expires_at

    def create_response(self, payload: Dict[str, Any]) -> "A2AMessage":
        """Create a response message to this message."""
        return A2AMessage(
            sender=self.recipient,
            recipient=self.sender,
            message_type=MessageType.RESPONSE,
            payload=payload,
            conversation_id=self.conversation_id,
            correlation_id=self.id,
            in_reply_to=self.id,
            metadata=MessageMetadata(
                priority=self.metadata.priority,
                security_level=self.metadata.security_level,
            ),
        )

    def create_acknowledgment(self) -> "A2AMessage":
        """Create an acknowledgment message."""
        return A2AMessage(
            sender=self.recipient,
            recipient=self.sender,
            message_type=MessageType.RESPONSE,
            payload={"acknowledged": True, "original_message_id": str(self.id)},
            conversation_id=self.conversation_id,
            correlation_id=self.id,
            in_reply_to=self.id,
            metadata=MessageMetadata(priority=MessagePriority.HIGH),
        )

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat(),
            UUID: lambda v: str(v),
        }


class AgentCapabilityAdvertisement(BaseModel):
    """Agent capability advertisement for discovery."""

    agent_id: UUID
    agent_type: str
    capabilities: List[str]
    supported_contracts: List[str] = Field(default_factory=list)
    max_concurrent_tasks: int = Field(default=10)
    average_response_time_ms: float = Field(default=1000.0)
    success_rate: float = Field(default=1.0)
    availability: float = Field(default=1.0)  # 0.0 to 1.0
    metadata: Dict[str, Any] = Field(default_factory=dict)
    advertised_at: datetime = Field(default_factory=datetime.utcnow)


class TaskDelegationRequest(BaseModel):
    """Request to delegate a task to another agent."""

    task_id: UUID = Field(default_factory=uuid4)
    task_type: str
    task_description: str
    required_capabilities: List[str]
    input_data: Dict[str, Any]
    deadline: Optional[datetime] = None
    priority: MessagePriority = Field(default=MessagePriority.MEDIUM)
    contract: Optional[Dict[str, Any]] = None


class TaskDelegationResponse(BaseModel):
    """Response to a task delegation request."""

    task_id: UUID
    accepted: bool
    estimated_completion_time: Optional[datetime] = None
    rejection_reason: Optional[str] = None
    assigned_agent_id: Optional[UUID] = None


class CommunicationContract(BaseModel):
    """Contract for agent communication."""

    contract_id: UUID = Field(default_factory=uuid4)
    name: str
    description: str
    version: str = Field(default="1.0")

    # Pre-conditions (what must be true before)
    preconditions: Dict[str, Any] = Field(default_factory=dict)

    # Post-conditions (what must be true after)
    postconditions: Dict[str, Any] = Field(default_factory=dict)

    # Expected input schema
    input_schema: Dict[str, Any] = Field(default_factory=dict)

    # Expected output schema
    output_schema: Dict[str, Any] = Field(default_factory=dict)

    # Timeout and retry policies
    timeout_seconds: int = Field(default=30)
    max_retries: int = Field(default=3)

    # SLA (Service Level Agreement)
    sla: Dict[str, Any] = Field(default_factory=dict)

    def validate_input(self, input_data: Dict[str, Any]) -> tuple[bool, Optional[str]]:
        """Validate input against schema."""
        # Simplified validation - in production, use jsonschema
        if not self.input_schema:
            return True, None

        for required_field in self.input_schema.get("required", []):
            if required_field not in input_data:
                return False, f"Missing required field: {required_field}"

        return True, None

    def validate_output(self, output_data: Dict[str, Any]) -> tuple[bool, Optional[str]]:
        """Validate output against schema."""
        if not self.output_schema:
            return True, None

        for required_field in self.output_schema.get("required", []):
            if required_field not in output_data:
                return False, f"Missing required field: {required_field}"

        return True, None


class DeadLetterMessage(BaseModel):
    """Message that failed delivery and moved to dead letter queue."""

    original_message: A2AMessage
    failure_reason: str
    failure_timestamp: datetime = Field(default_factory=datetime.utcnow)
    retry_count: int = Field(default=0)
    last_error: Optional[str] = None
    can_retry: bool = Field(default=True)


class MessageDeliveryReceipt(BaseModel):
    """Receipt for message delivery."""

    message_id: UUID
    delivered_at: datetime = Field(default_factory=datetime.utcnow)
    delivered_to: UUID
    delivery_time_ms: float
    acknowledged: bool = Field(default=False)
    acknowledged_at: Optional[datetime] = None


class A2AProtocolValidator:
    """Validator for A2A protocol compliance."""

    @staticmethod
    def validate_message(message: A2AMessage) -> tuple[bool, Optional[str]]:
        """
        Validate a message against A2A protocol rules.

        Returns:
            Tuple of (is_valid, error_message)
        """
        # Check if expired
        if message.is_expired():
            return False, "Message has expired"

        # Validate message type specific rules
        if message.message_type == MessageType.RESPONSE:
            if not message.in_reply_to:
                return False, "RESPONSE messages must have 'in_reply_to' field"

        # Validate payload exists for certain message types (but can be empty dict)
        if message.message_type in [MessageType.REQUEST, MessageType.DELEGATE]:
            if message.payload is None:
                return False, f"{message.message_type} messages must have a payload"

        # Validate security level matches payload sensitivity
        if message.metadata.security_level == SecurityLevel.SECRET:
            if not message.metadata.encryption_enabled:
                return False, "SECRET security level requires encryption"

        return True, None

    @staticmethod
    def validate_contract_compliance(
        message: A2AMessage, contract: CommunicationContract
    ) -> tuple[bool, Optional[str]]:
        """Validate message against a contract."""
        # Validate input
        if message.message_type == MessageType.REQUEST:
            is_valid, error = contract.validate_input(message.payload)
            if not is_valid:
                return False, f"Input validation failed: {error}"

        # Validate output
        if message.message_type == MessageType.RESPONSE:
            is_valid, error = contract.validate_output(message.payload)
            if not is_valid:
                return False, f"Output validation failed: {error}"

        return True, None


class MessageRouter:
    """Routes messages between agents."""

    def __init__(self) -> None:
        self._routes: Dict[UUID, Any] = {}  # agent_id -> handler
        self._subscriptions: Dict[str, List[UUID]] = {}  # topic -> [agent_ids]
        self._capabilities: Dict[UUID, List[str]] = {}  # agent_id -> capabilities
        self._agent_types: Dict[UUID, str] = {}  # agent_id -> agent_type

    async def register_agent(
        self,
        agent_id: UUID,
        agent_type: Optional[str] = None,
        capabilities: Optional[List[Any]] = None,
        handler: Optional[Any] = None,
    ) -> None:
        """Register an agent with optional capabilities."""
        if handler is not None:
            self._routes[agent_id] = handler

        if agent_type is not None:
            self._agent_types[agent_id] = agent_type

        if capabilities is not None:
            # Convert capability objects to strings
            self._capabilities[agent_id] = [
                str(cap.value) if hasattr(cap, 'value') else str(cap)
                for cap in capabilities
            ]

    def unregister_agent(self, agent_id: UUID) -> None:
        """Unregister an agent."""
        if agent_id in self._routes:
            del self._routes[agent_id]

    def subscribe(self, agent_id: UUID, topic: str) -> None:
        """Subscribe an agent to a topic."""
        if topic not in self._subscriptions:
            self._subscriptions[topic] = []
        if agent_id not in self._subscriptions[topic]:
            self._subscriptions[topic].append(agent_id)

    def unsubscribe(self, agent_id: UUID, topic: str) -> None:
        """Unsubscribe an agent from a topic."""
        if topic in self._subscriptions:
            self._subscriptions[topic] = [
                aid for aid in self._subscriptions[topic] if aid != agent_id
            ]

    async def route(self, message: A2AMessage) -> Optional[UUID]:
        """
        Determine the route for a message.

        Returns the agent ID that should receive the message, or None if routing fails.
        This is used for routing decisions without actually sending the message.
        """
        # For broadcast messages, return None (multiple recipients)
        if message.message_type == MessageType.BROADCAST:
            return None

        # Check if this is capability-based routing
        if message.recipient.type.startswith("capability:"):
            # Extract the capability name
            capability = message.recipient.type.split(":", 1)[1]

            # Find an agent with this capability (simple: return first match)
            for agent_id, caps in self._capabilities.items():
                if capability.upper() in [c.upper() for c in caps]:
                    return agent_id

            # No agent found with this capability
            return None

        # For direct messages, return the recipient's ID
        return message.recipient.id

    async def route_message(self, message: A2AMessage) -> None:
        """Route a message to its recipient."""
        # Validate message
        is_valid, error = A2AProtocolValidator.validate_message(message)
        if not is_valid:
            raise ValueError(f"Invalid message: {error}")

        # Handle broadcast
        if message.message_type == MessageType.BROADCAST:
            await self._broadcast(message)
            return

        # Route to specific recipient
        handler = self._routes.get(message.recipient.id)
        if handler:
            await handler(message)
        else:
            raise ValueError(f"No route to agent {message.recipient.id}")

    async def _broadcast(self, message: A2AMessage) -> None:
        """Broadcast message to all subscribed agents."""
        topic = message.payload.get("topic", "default")
        subscribers = self._subscriptions.get(topic, [])

        for agent_id in subscribers:
            handler = self._routes.get(agent_id)
            if handler:
                await handler(message)
