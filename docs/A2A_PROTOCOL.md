# 📡 A2A Protocol Documentation

Agent-to-Agent (A2A) communication protocol specification.

## Overview

The A2A Protocol standardizes communication between agents in the framework.

## Message Structure

```python
from agentic.communication.a2a_protocol import A2AMessage, MessageType, AgentIdentifier

message = A2AMessage(
    sender=AgentIdentifier(id=sender_id, type="coordinator"),
    recipient=AgentIdentifier(id=recipient_id, type="worker"),
    message_type=MessageType.REQUEST,
    payload={"task": "process_data"},
    metadata={
        "priority": MessagePriority.HIGH,
        "ttl": 3600
    }
)
```

## Message Types

| Type | Purpose | Response Required |
|------|---------|-------------------|
| REQUEST | Ask for information | Yes |
| RESPONSE | Reply to request | No |
| DELEGATE | Assign task | Optional |
| BROADCAST | Notify multiple agents | No |

## Priority Levels

- `CRITICAL`: Immediate processing
- `HIGH`: Priority processing
- `MEDIUM`: Normal processing (default)
- `LOW`: Background processing

## Delivery Modes

Supported by MessageBroker:

1. **At-Most-Once**: Fire and forget
2. **At-Least-Once**: Retry until acknowledged
3. **Exactly-Once**: Deduplication + acknowledgment

## Example Usage

### Request-Response Pattern

```python
# Send request
request = A2AMessage(
    sender=AgentIdentifier(id=requester_id, type="client"),
    recipient=AgentIdentifier(id=worker_id, type="worker"),
    message_type=MessageType.REQUEST,
    payload={"action": "analyze", "data": data},
)
await message_bus.send_message(request)

# Worker handles and responds
response = request.create_response({"result": analysis})
await message_bus.send_message(response)
```

### Broadcast Pattern

```python
# Subscribe to topic
await message_bus.subscribe(agent_id, "updates")

# Broadcast message
broadcast = A2AMessage(
    sender=AgentIdentifier(id=sender_id, type="broadcaster"),
    recipient=AgentIdentifier(id=uuid4(), type="broadcast"),
    message_type=MessageType.BROADCAST,
    payload={"announcement": "System update"},
    metadata={"topic": "updates"}
)
await message_bus.send_message(broadcast)
```

## Related Documentation

- [Architecture](ARCHITECTURE.md)
- [Agent Development](AGENT_DEVELOPMENT.md)
- [API Reference](API_REFERENCE.md)

---

_See `src/communication/a2a_protocol.py` for complete implementation._
