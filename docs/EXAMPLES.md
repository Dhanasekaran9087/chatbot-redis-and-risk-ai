# 📚 Examples

Real-world examples and patterns for the Agentic AI Framework.

## Table of Contents

- [Basic Examples](#basic-examples)
- [Communication Patterns](#communication-patterns)
- [Memory Systems](#memory-systems)
- [Tool Integration](#tool-integration)
- [Multi-Agent Systems](#multi-agent-systems)
- [Production Patterns](#production-patterns)

## 🎯 Basic Examples

### 1. Simple Worker Agent

The simplest agent that processes tasks:

```python
import asyncio
from agentic.core.base_agent import BaseAgent
from agentic.core.agent_factory import AgentSpecification, get_agent_factory
from agentic.core.lifecycle_manager import get_lifecycle_manager, SpawnPermission
from langgraph.graph import StateGraph

class WorkerAgent(BaseAgent):
    """A simple worker agent."""

    async def _build_state_graph(self):
        """Define the workflow."""
        workflow = StateGraph(dict)
        workflow.add_node("process", self._process_task)
        workflow.set_entry_point("process")
        workflow.set_finish_point("process")
        return workflow

    async def _process_task(self, state: dict) -> dict:
        """Process a task."""
        task = state.get("task", "No task")
        print(f"Processing: {task}")
        return {"status": "completed", "result": f"Processed: {task}"}

    async def do_work(self, task: str):
        """Public method to do work."""
        return await self.execute({"task": task})

async def main():
    # Initialize managers
    lifecycle = get_lifecycle_manager()
    await lifecycle.start()

    factory = get_agent_factory()
    factory.register_agent_class("worker", WorkerAgent)

    # Create agent
    spec = AgentSpecification(
        agent_type="worker",
        name="my_worker",
    )

    worker = await factory.create_from_specification(spec)

    await lifecycle.register_agent(
        agent_id=worker.agent_id,
        agent_type="worker",
    )

    # Use the agent
    result = await worker.do_work("Calculate statistics")
    print(f"Result: {result}")

    # Cleanup
    await lifecycle.unregister_agent(worker.agent_id)
    await lifecycle.stop()

if __name__ == "__main__":
    asyncio.run(main())
```

### 2. Stateful Agent with Context

An agent that maintains context across executions:

```python
from typing import Dict, Any
from agentic.core.base_agent import BaseAgent
from langgraph.graph import StateGraph

class StatefulAgent(BaseAgent):
    """Agent that maintains state."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.context = {"requests_processed": 0}

    async def _build_state_graph(self):
        workflow = StateGraph(dict)
        workflow.add_node("init", self._init_context)
        workflow.add_node("process", self._process_with_context)
        workflow.add_node("update", self._update_context)

        workflow.set_entry_point("init")
        workflow.add_edge("init", "process")
        workflow.add_edge("process", "update")
        workflow.set_finish_point("update")

        return workflow

    async def _init_context(self, state: dict) -> dict:
        """Initialize context."""
        state["context"] = self.context.copy()
        return state

    async def _process_with_context(self, state: dict) -> dict:
        """Process using context."""
        request = state.get("request", "")
        count = state["context"]["requests_processed"]

        state["response"] = f"Processing request #{count + 1}: {request}"
        return state

    async def _update_context(self, state: dict) -> dict:
        """Update context."""
        self.context["requests_processed"] += 1
        state["context"] = self.context.copy()
        return state

# Usage example
async def demo():
    lifecycle = get_lifecycle_manager()
    await lifecycle.start()

    factory = get_agent_factory()
    factory.register_agent_class("stateful", StatefulAgent)

    spec = AgentSpecification(agent_type="stateful", name="stateful_agent")
    agent = await factory.create_from_specification(spec)

    await lifecycle.register_agent(agent.agent_id, "stateful")

    # Execute multiple times - context persists
    for i in range(3):
        result = await agent.execute({"request": f"Request {i+1}"})
        print(result["response"])

    await lifecycle.unregister_agent(agent.agent_id)
    await lifecycle.stop()
```

## 📡 Communication Patterns

### 1. Request-Response Pattern

```python
from agentic.communication.communication_manager import CommunicationManager
from agentic.communication.a2a_protocol import MessageType

class RequestAgent(BaseAgent):
    """Agent that sends requests."""

    async def _build_state_graph(self):
        workflow = StateGraph(dict)
        workflow.add_node("start", lambda x: x)
        workflow.set_entry_point("start")
        workflow.set_finish_point("start")
        return workflow

    async def send_request(self, recipient_id, task: str):
        """Send a request to another agent."""
        comm_manager = CommunicationManager()

        success = await comm_manager.send_message(
            sender_id=self.agent_id,
            sender_type="requester",
            recipient_id=recipient_id,
            recipient_type="worker",
            message_type=MessageType.REQUEST,
            payload={"task": task, "sender": str(self.agent_id)},
        )

        return success

class ResponseAgent(BaseAgent):
    """Agent that responds to requests."""

    async def _build_state_graph(self):
        workflow = StateGraph(dict)
        workflow.add_node("start", lambda x: x)
        workflow.set_entry_point("start")
        workflow.set_finish_point("start")
        return workflow

    async def process_request(self, message):
        """Process incoming request."""
        task = message.payload.get("task", "")
        result = f"Completed: {task}"

        # Send response
        comm_manager = CommunicationManager()
        await comm_manager.send_message(
            sender_id=self.agent_id,
            sender_type="worker",
            recipient_id=message.sender.id,
            recipient_type="requester",
            message_type=MessageType.RESPONSE,
            payload={"result": result},
        )

# Demo
async def request_response_demo():
    lifecycle = get_lifecycle_manager()
    await lifecycle.start()

    comm_manager = CommunicationManager()
    await comm_manager.start()

    factory = get_agent_factory()
    factory.register_agent_class("requester", RequestAgent)
    factory.register_agent_class("worker", ResponseAgent)

    # Create agents
    requester = await factory.create_from_specification(
        AgentSpecification(agent_type="requester", name="requester")
    )
    worker = await factory.create_from_specification(
        AgentSpecification(agent_type="worker", name="worker")
    )

    await lifecycle.register_agent(requester.agent_id, "requester")
    await lifecycle.register_agent(worker.agent_id, "worker")

    # Send request
    await requester.send_request(worker.agent_id, "Analyze data")

    # Wait for processing
    await asyncio.sleep(0.5)

    # Cleanup
    await lifecycle.unregister_agent(requester.agent_id)
    await lifecycle.unregister_agent(worker.agent_id)
    await comm_manager.stop()
    await lifecycle.stop()
```

### 2. Broadcast Pattern

```python
from agentic.communication.communication_manager import CommunicationManager
from agentic.communication.a2a_protocol import MessageType

class BroadcasterAgent(BaseAgent):
    """Agent that broadcasts announcements."""

    async def _build_state_graph(self):
        workflow = StateGraph(dict)
        workflow.add_node("start", lambda x: x)
        workflow.set_entry_point("start")
        workflow.set_finish_point("start")
        return workflow

    async def announce(self, topic: str, message: str):
        """Broadcast an announcement."""
        comm_manager = CommunicationManager()

        from uuid import uuid4
        success = await comm_manager.send_message(
            sender_id=self.agent_id,
            sender_type="broadcaster",
            recipient_id=uuid4(),  # Broadcast recipient
            recipient_type="broadcast",
            message_type=MessageType.BROADCAST,
            payload={"announcement": message},
            metadata={"topic": topic},
        )

        return success

class SubscriberAgent(BaseAgent):
    """Agent that subscribes to broadcasts."""

    async def _build_state_graph(self):
        workflow = StateGraph(dict)
        workflow.add_node("start", lambda x: x)
        workflow.set_entry_point("start")
        workflow.set_finish_point("start")
        return workflow

    async def subscribe(self, topic: str):
        """Subscribe to a topic."""
        from agentic.communication.message_bus import get_message_bus

        message_bus = get_message_bus()
        await message_bus.subscribe(self.agent_id, topic)

    async def handle_broadcast(self, message):
        """Handle received broadcast."""
        announcement = message.payload.get("announcement", "")
        print(f"Agent {self.agent_id} received: {announcement}")
```

## 💾 Memory Systems

### 1. Episodic Memory Example

```python
from agentic.memory.memory_manager import MemoryManager
from agentic.memory.base_memory import MemoryType, MemoryImportance

class MemoryAwareAgent(BaseAgent):
    """Agent that uses memory."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.memory_manager = MemoryManager()

    async def _build_state_graph(self):
        workflow = StateGraph(dict)
        workflow.add_node("start", lambda x: x)
        workflow.set_entry_point("start")
        workflow.set_finish_point("start")
        return workflow

    async def initialize(self):
        """Initialize memory system."""
        await self.memory_manager.initialize()

    async def remember_event(self, event: str, importance: MemoryImportance):
        """Store an event in episodic memory."""
        await self.memory_manager.store(
            content=event,
            agent_id=self.agent_id,
            memory_type=MemoryType.EPISODIC,
            importance=importance,
            metadata={"timestamp": asyncio.get_event_loop().time()},
        )

    async def recall_events(self, query: str):
        """Recall relevant events."""
        return await self.memory_manager.retrieve(
            agent_id=self.agent_id,
            memory_type=MemoryType.EPISODIC,
            query=query,
            max_results=5,
        )

# Usage
async def memory_demo():
    lifecycle = get_lifecycle_manager()
    await lifecycle.start()

    factory = get_agent_factory()
    factory.register_agent_class("memory_agent", MemoryAwareAgent)

    agent = await factory.create_from_specification(
        AgentSpecification(agent_type="memory_agent", name="memory_agent")
    )

    await lifecycle.register_agent(agent.agent_id, "memory_agent")
    await agent.initialize()

    # Store memories
    await agent.remember_event(
        "User requested data analysis",
        MemoryImportance.HIGH
    )
    await agent.remember_event(
        "Analysis completed successfully",
        MemoryImportance.MEDIUM
    )

    # Recall
    memories = await agent.recall_events("analysis")
    for memory in memories:
        print(f"Remembered: {memory.content}")

    await lifecycle.unregister_agent(agent.agent_id)
    await lifecycle.stop()
```

### 2. Semantic Memory Example

```python
from agentic.memory.base_memory import MemoryType

class KnowledgeAgent(BaseAgent):
    """Agent with semantic knowledge."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.memory_manager = MemoryManager()

    async def _build_state_graph(self):
        workflow = StateGraph(dict)
        workflow.add_node("start", lambda x: x)
        workflow.set_entry_point("start")
        workflow.set_finish_point("start")
        return workflow

    async def learn_fact(self, fact: str, category: str):
        """Learn a new fact."""
        await self.memory_manager.store(
            content=fact,
            agent_id=self.agent_id,
            memory_type=MemoryType.SEMANTIC,
            importance=MemoryImportance.HIGH,
            metadata={"category": category},
        )

    async def query_knowledge(self, question: str):
        """Query semantic knowledge."""
        return await self.memory_manager.retrieve(
            agent_id=self.agent_id,
            memory_type=MemoryType.SEMANTIC,
            query=question,
            max_results=3,
        )

# Usage
async def knowledge_demo():
    lifecycle = get_lifecycle_manager()
    await lifecycle.start()

    factory = get_agent_factory()
    factory.register_agent_class("knowledge", KnowledgeAgent)

    agent = await factory.create_from_specification(
        AgentSpecification(agent_type="knowledge", name="knowledge_agent")
    )

    await lifecycle.register_agent(agent.agent_id, "knowledge")
    await agent.memory_manager.initialize()

    # Teach facts
    await agent.learn_fact("Python is a high-level programming language", "programming")
    await agent.learn_fact("Async/await enables concurrent execution", "programming")

    # Query knowledge
    knowledge = await agent.query_knowledge("What is Python?")
    for item in knowledge:
        print(f"Knowledge: {item.content}")

    await lifecycle.unregister_agent(agent.agent_id)
    await lifecycle.stop()
```

## 🔧 Tool Integration

### 1. Using Built-in Tools

```python
from agentic.tools.tool_manager import get_tool_manager
from agentic.tools.builtin_tools import get_builtin_tools

class ToolUsingAgent(BaseAgent):
    """Agent that uses tools."""

    async def _build_state_graph(self):
        workflow = StateGraph(dict)
        workflow.add_node("start", lambda x: x)
        workflow.set_entry_point("start")
        workflow.set_finish_point("start")
        return workflow

    async def analyze_text(self, text: str):
        """Analyze text using tools."""
        tool_manager = get_tool_manager()

        result = await tool_manager.execute_tool(
            tool_name="text_analysis",
            parameters={
                "text": text,
                "operations": ["word_count", "char_count"],
            },
            agent_id=self.agent_id,
        )

        return result.output if result.success else None

# Usage
async def tool_demo():
    lifecycle = get_lifecycle_manager()
    await lifecycle.start()

    tool_manager = get_tool_manager()
    for tool in get_builtin_tools():
        await tool_manager.register_tool(tool)

    factory = get_agent_factory()
    factory.register_agent_class("tool_agent", ToolUsingAgent)

    agent = await factory.create_from_specification(
        AgentSpecification(agent_type="tool_agent", name="tool_agent")
    )

    await lifecycle.register_agent(agent.agent_id, "tool_agent")

    # Use tool
    result = await agent.analyze_text("This is a test sentence with multiple words.")
    print(f"Analysis: {result}")

    await lifecycle.unregister_agent(agent.agent_id)
    await lifecycle.stop()
```

### 2. Custom Tool Creation

```python
from agentic.tools.base_tool import BaseTool
from pydantic import BaseModel, Field

class CalculatorToolInput(BaseModel):
    """Input for calculator tool."""
    operation: str = Field(description="Operation: add, subtract, multiply, divide")
    a: float = Field(description="First number")
    b: float = Field(description="Second number")

class CalculatorTool(BaseTool):
    """Custom calculator tool."""

    name: str = "calculator"
    description: str = "Perform basic calculations"

    def get_input_schema(self):
        return CalculatorToolInput

    async def execute(self, **kwargs) -> Dict[str, Any]:
        """Execute calculation."""
        operation = kwargs["operation"]
        a = kwargs["a"]
        b = kwargs["b"]

        if operation == "add":
            result = a + b
        elif operation == "subtract":
            result = a - b
        elif operation == "multiply":
            result = a * b
        elif operation == "divide":
            result = a / b if b != 0 else "Error: Division by zero"
        else:
            return {"success": False, "error": "Unknown operation"}

        return {"success": True, "result": result}

# Register and use
async def custom_tool_demo():
    tool_manager = get_tool_manager()
    calculator = CalculatorTool()
    await tool_manager.register_tool(calculator)

    # Use the tool
    result = await tool_manager.execute_tool(
        tool_name="calculator",
        parameters={"operation": "multiply", "a": 5, "b": 7},
        agent_id=uuid4(),
    )

    print(f"Result: {result.output}")
```

## 👥 Multi-Agent Systems

### 1. Coordinator-Worker Pattern

```python
class CoordinatorAgent(BaseAgent):
    """Coordinates multiple workers."""

    async def _build_state_graph(self):
        workflow = StateGraph(dict)
        workflow.add_node("start", lambda x: x)
        workflow.set_entry_point("start")
        workflow.set_finish_point("start")
        return workflow

    async def coordinate_task(self, task_data: list, num_workers: int = 3):
        """Distribute tasks to workers."""
        # Spawn workers
        workers = await self.spawn_swarm(
            agent_type="worker",
            count=num_workers,
        )

        # Distribute work
        results = []
        for worker, data in zip(workers, task_data):
            result = await worker.do_work(data)
            results.append(result)

        return results

# Usage
async def coordinator_demo():
    lifecycle = get_lifecycle_manager()
    await lifecycle.start()

    factory = get_agent_factory()
    factory.register_agent_class("coordinator", CoordinatorAgent)
    factory.register_agent_class("worker", WorkerAgent)

    coordinator = await factory.create_from_specification(
        AgentSpecification(agent_type="coordinator", name="coordinator")
    )

    await lifecycle.register_agent(
        coordinator.agent_id,
        "coordinator",
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Coordinate tasks
    task_data = ["Task 1", "Task 2", "Task 3"]
    results = await coordinator.coordinate_task(task_data)

    print(f"Results: {results}")

    # Cleanup cascades to all children
    await lifecycle.unregister_agent(coordinator.agent_id, cascade=True)
    await lifecycle.stop()
```

### 2. Hierarchical Agent Structure

```python
async def hierarchical_demo():
    """Create a three-level hierarchy."""
    lifecycle = get_lifecycle_manager()
    await lifecycle.start()

    factory = get_agent_factory()
    factory.register_agent_class("coordinator", CoordinatorAgent)
    factory.register_agent_class("worker", WorkerAgent)

    # Create root coordinator
    root = await factory.create_from_specification(
        AgentSpecification(agent_type="coordinator", name="root")
    )

    await lifecycle.register_agent(
        root.agent_id,
        "coordinator",
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Root spawns sub-coordinators
    sub_coordinators = await root.spawn_swarm(
        agent_type="coordinator",
        count=2,
    )

    # Each sub-coordinator spawns workers
    all_workers = []
    for sub_coord in sub_coordinators:
        workers = await sub_coord.spawn_swarm(
            agent_type="worker",
            count=2,
        )
        all_workers.extend(workers)

    # View hierarchy
    tree = lifecycle.get_family_tree(root.agent_id)
    print(f"Hierarchy: {tree}")

    # Cleanup (cascades to all descendants)
    await lifecycle.unregister_agent(root.agent_id, cascade=True)
    await lifecycle.stop()
```

## 🏭 Production Patterns

### 1. Resilient Agent with Retry

```python
from tenacity import retry, stop_after_attempt, wait_exponential

class ResilientAgent(BaseAgent):
    """Agent with retry logic."""

    async def _build_state_graph(self):
        workflow = StateGraph(dict)
        workflow.add_node("start", lambda x: x)
        workflow.set_entry_point("start")
        workflow.set_finish_point("start")
        return workflow

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10)
    )
    async def resilient_operation(self, data: dict):
        """Operation with automatic retry."""
        # Simulate potentially failing operation
        result = await self._risky_operation(data)
        return result

    async def _risky_operation(self, data: dict):
        """Simulated risky operation."""
        # Your logic here
        return {"status": "success", "data": data}
```

### 2. Agent with Health Checks

```python
from datetime import datetime

class HealthMonitoredAgent(BaseAgent):
    """Agent with health monitoring."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.last_activity = datetime.now()
        self.error_count = 0

    async def _build_state_graph(self):
        workflow = StateGraph(dict)
        workflow.add_node("start", lambda x: x)
        workflow.set_entry_point("start")
        workflow.set_finish_point("start")
        return workflow

    async def get_health(self) -> dict:
        """Get agent health status."""
        return {
            "agent_id": str(self.agent_id),
            "status": "healthy" if self.error_count < 5 else "unhealthy",
            "last_activity": self.last_activity.isoformat(),
            "error_count": self.error_count,
        }

    async def process_with_monitoring(self, data: dict):
        """Process with health monitoring."""
        try:
            result = await self.execute(data)
            self.last_activity = datetime.now()
            return result
        except Exception as e:
            self.error_count += 1
            raise
```

### 3. Agent Pool Pattern

```python
from agentic.core.agent_factory import AgentPool

async def pool_demo():
    """Use agent pool for efficient resource usage."""
    lifecycle = get_lifecycle_manager()
    await lifecycle.start()

    factory = get_agent_factory()
    factory.register_agent_class("worker", WorkerAgent)

    # Create agent pool
    pool = AgentPool(
        agent_type="worker",
        min_size=3,
        max_size=10,
    )

    await pool.initialize()

    # Acquire agent from pool
    async with pool.acquire() as agent:
        result = await agent.do_work("Task from pool")
        print(f"Result: {result}")

    # Agent automatically returns to pool

    # Shutdown pool
    await pool.shutdown()
    await lifecycle.stop()
```

## 🚀 Complete Example: Data Processing Pipeline

```python
"""
Complete example: Multi-agent data processing pipeline
"""

class DataCollectorAgent(BaseAgent):
    """Collects data from sources."""

    async def _build_state_graph(self):
        workflow = StateGraph(dict)
        workflow.add_node("collect", self._collect_data)
        workflow.set_entry_point("collect")
        workflow.set_finish_point("collect")
        return workflow

    async def _collect_data(self, state: dict) -> dict:
        """Collect data."""
        source = state.get("source", "default")
        # Simulate data collection
        state["data"] = [f"data_{i}" for i in range(10)]
        return state

class DataProcessorAgent(BaseAgent):
    """Processes collected data."""

    async def _build_state_graph(self):
        workflow = StateGraph(dict)
        workflow.add_node("process", self._process_data)
        workflow.set_entry_point("process")
        workflow.set_finish_point("process")
        return workflow

    async def _process_data(self, state: dict) -> dict:
        """Process data."""
        data = state.get("data", [])
        # Simulate processing
        state["processed"] = [item.upper() for item in data]
        return state

class DataAggregatorAgent(BaseAgent):
    """Aggregates processed data."""

    async def _build_state_graph(self):
        workflow = StateGraph(dict)
        workflow.add_node("aggregate", self._aggregate_data)
        workflow.set_entry_point("aggregate")
        workflow.set_finish_point("aggregate")
        return workflow

    async def _aggregate_data(self, state: dict) -> dict:
        """Aggregate data."""
        processed = state.get("processed", [])
        state["summary"] = {
            "total": len(processed),
            "sample": processed[:3],
        }
        return state

async def pipeline_demo():
    """Run complete pipeline."""
    lifecycle = get_lifecycle_manager()
    await lifecycle.start()

    comm_manager = CommunicationManager()
    await comm_manager.start()

    factory = get_agent_factory()
    factory.register_agent_class("collector", DataCollectorAgent)
    factory.register_agent_class("processor", DataProcessorAgent)
    factory.register_agent_class("aggregator", DataAggregatorAgent)

    # Create agents
    collector = await factory.create_from_specification(
        AgentSpecification(agent_type="collector", name="collector")
    )
    processor = await factory.create_from_specification(
        AgentSpecification(agent_type="processor", name="processor")
    )
    aggregator = await factory.create_from_specification(
        AgentSpecification(agent_type="aggregator", name="aggregator")
    )

    # Register all
    await lifecycle.register_agent(collector.agent_id, "collector")
    await lifecycle.register_agent(processor.agent_id, "processor")
    await lifecycle.register_agent(aggregator.agent_id, "aggregator")

    # Execute pipeline
    collected = await collector.execute({"source": "api"})
    processed = await processor.execute(collected)
    result = await aggregator.execute(processed)

    print(f"Pipeline result: {result['summary']}")

    # Cleanup
    await lifecycle.unregister_agent(collector.agent_id)
    await lifecycle.unregister_agent(processor.agent_id)
    await lifecycle.unregister_agent(aggregator.agent_id)
    await comm_manager.stop()
    await lifecycle.stop()

if __name__ == "__main__":
    asyncio.run(pipeline_demo())
```

## 📚 Related Documentation

- [Getting Started](GETTING_STARTED.md) - Basic setup
- [Agent Development](AGENT_DEVELOPMENT.md) - Advanced agent patterns
- [A2A Protocol](A2A_PROTOCOL.md) - Communication details
- [Memory and Knowledge](MEMORY_AND_KNOWLEDGE.md) - Memory systems
- [Testing](TESTING.md) - Testing patterns

---

**Want more examples?** Check the `tests/` directory for 118 comprehensive test examples covering all framework features.
