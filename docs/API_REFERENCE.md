# API Reference

Complete API documentation for all modules in the Agentic AI Framework.

---

## Table of Contents

- [Core Module](#core-module)
- [Communication Module](#communication-module)
- [Memory Module](#memory-module)
- [Orchestration Module](#orchestration-module)
- [Tools Module](#tools-module)
- [Security Module](#security-module)
- [Observability Module](#observability-module)
- [Recovery Module](#recovery-module)

---

## Core Module

### BaseAgent

The abstract base class for all agents in the framework.

```python
from agentic.core.base_agent import BaseAgent, AgentConfig

class MyAgent(BaseAgent):
    async def process_task(self, task: Dict[str, Any]) -> TaskResult:
        # Implement task processing
        pass
```

#### Constructor

```python
BaseAgent(config: AgentConfig)
```

**AgentConfig Fields:**
| Field | Type | Description |
|-------|------|-------------|
| `name` | `str` | Agent name |
| `description` | `str` | Agent description |
| `agent_type` | `str` | Type identifier |
| `capabilities` | `List[AgentCapability]` | Agent capabilities |
| `parent_id` | `Optional[UUID]` | Parent agent ID |
| `security_context` | `Optional[SecurityContext]` | Security context |
| `config` | `Dict[str, Any]` | Additional configuration |

#### Core Methods

| Method | Signature | Description |
|--------|-----------|-------------|
| `initialize` | `async def initialize() -> None` | Initialize agent resources |
| `process_task` | `async def process_task(task: Dict) -> TaskResult` | Process a task (abstract) |
| `handle_message` | `async def handle_message(message: A2AMessage) -> Optional[A2AMessage]` | Handle incoming message |
| `terminate` | `async def terminate() -> None` | Clean shutdown |
| `get_health` | `def get_health() -> HealthStatus` | Get health status |
| `spawn_swarm` | `async def spawn_swarm(...) -> List[BaseAgent]` | Spawn child agents |

#### Lifecycle Hooks

```python
# Register a hook
agent.register_hook("on_message", my_handler)

# Available hooks:
# - on_create: Called when agent is created
# - on_initialize: Called after initialization
# - on_message: Called when message received
# - on_task_start: Called before task execution
# - on_task_complete: Called after task completion
# - on_error: Called on error
# - on_terminate: Called before termination
```

---

### AgentLifecycleManager

Manages agent lifecycle, relationships, and resources.

```python
from agentic.core.lifecycle_manager import (
    AgentLifecycleManager,
    SpawnPermission,
    CascadePolicy,
    ResourceLimits
)

# Create manager with custom limits
limits = ResourceLimits(
    max_total_agents=1000,
    max_agents_per_parent=50,
    max_family_depth=5
)
manager = AgentLifecycleManager(limits=limits)
```

#### Methods

| Method | Signature | Description |
|--------|-----------|-------------|
| `start` | `async def start() -> None` | Start the manager |
| `stop` | `async def stop() -> None` | Stop the manager |
| `register_agent` | `async def register_agent(agent_id, agent_type, ...) -> None` | Register an agent |
| `unregister_agent` | `async def unregister_agent(agent_id, cascade=True) -> None` | Unregister an agent |
| `can_spawn` | `async def can_spawn(parent_id) -> Tuple[bool, str]` | Check spawn permission |
| `get_children` | `def get_children(agent_id) -> List[UUID]` | Get child agent IDs |
| `get_family_tree` | `def get_family_tree(agent_id) -> Dict` | Get full family tree |

#### Enums

**SpawnPermission:**
- `NONE` - Cannot spawn agents
- `LIMITED` - Can spawn with restrictions
- `UNLIMITED` - No restrictions

**CascadePolicy:**
- `CASCADE_ALL` - Terminate all children recursively
- `CASCADE_NONE` - Leave children running (orphan)
- `ORPHAN_ADOPT` - Re-assign to grandparent or system

---

### AgentRegistry

Central registry for agent discovery and lookup.

```python
from agentic.core.registry import AgentRegistry

registry = AgentRegistry()
registry.register(agent)
found_agent = registry.get(agent_id)
all_agents = registry.get_all_agents()
```

#### Methods

| Method | Signature | Description |
|--------|-----------|-------------|
| `register` | `def register(agent: BaseAgent) -> None` | Register an agent |
| `unregister` | `def unregister(agent_id: UUID) -> None` | Unregister an agent |
| `get` | `def get(agent_id: UUID) -> Optional[BaseAgent]` | Get agent by ID |
| `get_by_type` | `def get_by_type(agent_type: str) -> List[BaseAgent]` | Get agents by type |
| `get_by_capability` | `def get_by_capability(capability: str) -> List[BaseAgent]` | Get agents by capability |
| `get_all_agents` | `def get_all_agents() -> List[BaseAgent]` | Get all agents |

---

### AgentFactory

Factory for creating agents from specifications.

```python
from agentic.core.agent_factory import AgentFactory, AgentSpecification

factory = AgentFactory()
factory.register_type("worker", WorkerAgent)

spec = AgentSpecification(
    agent_type="worker",
    name="Worker-1",
    capabilities=["processing", "analysis"]
)
agent = await factory.create_from_specification(spec)
```

---

## Communication Module

### A2AMessage

Standard message format for inter-agent communication.

```python
from agentic.communication.a2a_protocol import (
    A2AMessage,
    MessageType,
    MessagePriority,
    AgentIdentifier
)

message = A2AMessage(
    sender=AgentIdentifier(id=sender_id, type="worker"),
    recipient=AgentIdentifier(id=recipient_id, type="coordinator"),
    message_type=MessageType.REQUEST,
    payload={"action": "process", "data": {...}}
)
```

#### Message Types

| Type | Description |
|------|-------------|
| `REQUEST` | Request an action |
| `RESPONSE` | Response to a request |
| `INFORM` | Informational message |
| `DELEGATE` | Delegate a task |
| `BROADCAST` | Broadcast to multiple agents |
| `QUERY` | Query for information |
| `SUBSCRIBE` | Subscribe to events |
| `UNSUBSCRIBE` | Unsubscribe from events |

#### Message Fields

| Field | Type | Description |
|-------|------|-------------|
| `id` | `UUID` | Unique message ID |
| `sender` | `AgentIdentifier` | Sender information |
| `recipient` | `AgentIdentifier` | Recipient information |
| `message_type` | `MessageType` | Type of message |
| `payload` | `Dict[str, Any]` | Message content |
| `conversation_id` | `UUID` | Conversation tracking |
| `in_reply_to` | `Optional[UUID]` | Reply reference |
| `metadata` | `MessageMetadata` | Priority, TTL, security |

---

### MessageBroker

Advanced message broker with delivery guarantees.

```python
from agentic.communication.message_broker import MessageBroker, DeliveryMode

broker = MessageBroker(
    default_delivery_mode=DeliveryMode.AT_LEAST_ONCE,
    enable_deduplication=True
)

await broker.start()
await broker.register_agent(agent_id)
await broker.send(message)
messages = await broker.consume(agent_id, max_messages=10)
```

#### Delivery Modes

| Mode | Description |
|------|-------------|
| `AT_MOST_ONCE` | Fire and forget |
| `AT_LEAST_ONCE` | Retry until acknowledged |
| `EXACTLY_ONCE` | Deduplication + acknowledgment |

---

### MessageRouter

Capability-based message routing.

```python
from agentic.communication.message_router import MessageRouter

router = MessageRouter()
router.register_agent(agent_id, capabilities=["nlp", "classification"])
target = await router.route(message, required_capability="nlp")
```

---

## Memory Module

### Memory Types

```python
from agentic.memory.base_memory import MemoryType, MemoryImportance

# Memory types
MemoryType.EPISODIC   # Event-based memories
MemoryType.SEMANTIC   # Knowledge and facts
MemoryType.WORKING    # Short-term task context
MemoryType.SHARED     # Shared between agents
MemoryType.PROCEDURAL # How-to knowledge

# Importance levels
MemoryImportance.LOW
MemoryImportance.MEDIUM
MemoryImportance.HIGH
MemoryImportance.CRITICAL
```

### MemoryEntry

```python
from agentic.memory.base_memory import MemoryEntry, MemoryType

entry = MemoryEntry(
    agent_id=agent.agent_id,
    memory_type=MemoryType.SEMANTIC,
    content="Python is a programming language",
    importance=MemoryImportance.HIGH,
    tags=["programming", "python"],
    metadata={"source": "learning"}
)
```

### SemanticMemory

Long-term knowledge storage with semantic search.

```python
from agentic.memory.semantic_memory import SemanticMemory

memory = SemanticMemory()
await memory.store(entry)
results = await memory.search(MemoryQuery(
    query_text="programming languages",
    max_results=5,
    min_relevance=0.7
))
```

### EpisodicMemory

Event-based memory with temporal ordering.

```python
from agentic.memory.episodic_memory import EpisodicMemory

memory = EpisodicMemory(max_episodes=1000)
await memory.store(entry)
recent = await memory.get_recent(count=10)
```

### WorkingMemory

Short-term memory for active task context.

```python
from agentic.memory.working_memory import WorkingMemory

memory = WorkingMemory(capacity=100)
await memory.store(entry)
context = await memory.get_context()
```

### SharedMemory

Memory shared between multiple agents.

```python
from agentic.memory.shared_memory import SharedMemory

memory = SharedMemory()
await memory.store(entry)
# Search with namespace isolation
results = await memory.search(MemoryQuery(
    query_text="shared knowledge",
    metadata={"namespace": "team-alpha"}
))
```

---

## Orchestration Module

### WorkflowEngine

Execute complex workflows with state management.

```python
from agentic.orchestration.workflow_engine import WorkflowEngine
from agentic.orchestration.execution_graph import ExecutionGraphBuilder

# Build workflow graph
builder = ExecutionGraphBuilder(name="data-pipeline")
builder.add_entry_point("start")
builder.add_task_node("process", process_func)
builder.add_task_node("analyze", analyze_func)
builder.add_edge("start", "process")
builder.add_edge("process", "analyze")
builder.add_exit_point("analyze")
graph = builder.build()

# Execute workflow
engine = WorkflowEngine()
result = await engine.execute(workflow, initial_state)
```

### Execution Patterns

```python
# Sequential execution
result = await engine.execute_sequential(workflow, state)

# Parallel execution
result = await engine.execute_parallel(workflow, state)

# Saga pattern (with compensation)
result = await engine.execute_saga(workflow, state)
```

---

## Tools Module

### Tool Definition

```python
from agentic.tools.base_tool import Tool, ToolParameter, ToolResult

@Tool(
    name="calculator",
    description="Perform calculations",
    category="utility"
)
async def calculator(
    expression: str = ToolParameter(description="Math expression")
) -> ToolResult:
    result = eval(expression)  # Simplified example
    return ToolResult(success=True, data={"result": result})
```

### ToolManager

```python
from agentic.tools.tool_manager import ToolManager

manager = ToolManager()
await manager.discover_tools()
result = await manager.execute("calculator", expression="2 + 2")
```

### Sandbox

Secure code execution environment.

```python
from agentic.tools.sandbox import Sandbox, SandboxConfig

config = SandboxConfig(
    max_execution_time=5.0,
    max_memory_mb=100,
    allowed_imports=["math", "json"]
)
sandbox = Sandbox(config)
result = await sandbox.execute("print(2 + 2)")
```

---

## Security Module

### AuthManager

```python
from agentic.security.auth_manager import get_auth_manager

auth = get_auth_manager()

# User management
user = await auth.create_user("user@example.com", "password", roles=["developer"])
token = await auth.authenticate("user@example.com", "password")

# Token verification
claims = await auth.verify_token(token)

# Permission checking
has_access = auth.check_permission(user_id, "tools:execute")
```

### Roles and Permissions

| Role | Permissions |
|------|-------------|
| `admin` | All permissions |
| `developer` | `agents:*`, `tools:*`, `memory:*` |
| `operator` | `agents:read`, `tools:execute` |
| `viewer` | `agents:read`, `memory:read` |

---

## Observability Module

### AgenticLogger

```python
from agentic.observability.logger import AgenticLogger

logger = AgenticLogger(__name__)
logger.info("Agent started", agent_id=str(agent.agent_id))
logger.error("Task failed", error=str(e), task_id=task_id)
```

### Metrics

```python
from agentic.observability.metrics import get_metrics

metrics = get_metrics()
metrics.increment("tasks_completed", tags={"agent_type": "worker"})
metrics.gauge("active_agents", count)
metrics.histogram("task_duration", duration_ms)
```

### Tracer

```python
from agentic.observability.tracer import get_tracer

tracer = get_tracer()
with tracer.span("process_task") as span:
    span.set_attribute("task_id", task_id)
    # ... do work ...
```

---

## Recovery Module

### RetryPolicy

```python
from agentic.recovery.retry_policy import RetryPolicy, RetryConfig

config = RetryConfig(
    max_retries=3,
    base_delay=1.0,
    max_delay=30.0,
    exponential_base=2.0
)
policy = RetryPolicy(config)

result = await policy.execute(async_function, *args)
```

### CheckpointManager

```python
from agentic.recovery.checkpoint_manager import CheckpointManager

manager = CheckpointManager()
checkpoint_id = await manager.create(agent_id, state)
restored_state = await manager.restore(checkpoint_id)
```

---

## Common Types

### AgentStatus

```python
from agentic.core.types import AgentStatus

AgentStatus.CREATED      # Just created
AgentStatus.INITIALIZING # Initializing resources
AgentStatus.READY        # Ready to receive tasks
AgentStatus.IDLE         # Waiting for work
AgentStatus.RUNNING      # Processing a task
AgentStatus.PAUSED       # Temporarily paused
AgentStatus.TERMINATING  # Shutting down
AgentStatus.TERMINATED   # Fully stopped
AgentStatus.ERROR        # In error state
```

### TaskResult

```python
from agentic.core.types import TaskResult

result = TaskResult(
    success=True,
    result={"output": "processed data"},
    execution_time=1.5,
    metadata={"steps": 3}
)
```

---

[← Back to Index](INDEX.md)
