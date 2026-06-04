# 🚀 Getting Started with Agentic AI Framework

Welcome! This guide will get you up and running with the Agentic AI Framework in less than 15 minutes.

## 📋 Prerequisites

- Python 3.11 or 3.12
- pip or conda for package management
- Basic understanding of async Python
- OpenAI API key (or other LLM provider)

## 📦 Installation

### 1. Clone and Set Up Virtual Environment

```bash
git clone https://github.com/yourusername/agentic_ai_framework.git
cd agentic_ai_framework

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure Environment

Create a `.env` file in the project root:

```bash
# LLM Configuration
OPENAI_API_KEY=your_api_key_here
MODEL_NAME=gpt-4

# Framework Configuration
LOG_LEVEL=INFO
ENVIRONMENT=development
```

### 4. Verify Installation

```bash
pytest tests/test_agent_components.py -v
```

If tests pass, you're ready to go! ✅

## 🎯 Your First Agent

### Simple Worker Agent

Create a file `my_first_agent.py`:

```python
import asyncio
from uuid import uuid4
from agentic.core.base_agent import BaseAgent
from agentic.core.agent_factory import AgentSpecification, AgentFactory
from agentic.core.lifecycle_manager import LifecycleManager, SpawnPermission

class WorkerAgent(BaseAgent):
    """A simple worker agent that processes tasks."""

    async def _build_state_graph(self):
        """Define the agent's workflow using LangGraph."""
        from langgraph.graph import StateGraph

        workflow = StateGraph(dict)
        workflow.add_node("process", self._process_task)
        workflow.set_entry_point("process")
        workflow.set_finish_point("process")

        return workflow

    async def _process_task(self, state: dict) -> dict:
        """Process a task."""
        task = state.get("task", "No task provided")
        print(f"Processing task: {task}")

        result = {
            "status": "completed",
            "task": task,
            "result": f"Processed: {task}"
        }

        return result

    async def process(self, input_data):
        """Public interface to process input."""
        return await self.execute({"task": input_data})

async def main():
    # Initialize lifecycle manager
    lifecycle_manager = LifecycleManager()

    # Create agent factory
    factory = AgentFactory(lifecycle_manager)

    # Create agent specification
    spec = AgentSpecification(
        agent_type="worker",
        name="my_first_worker",
        capabilities=["task_processing"],
    )

    # Create the agent
    agent = await factory.create_from_specification(spec)

    # Register with lifecycle manager
    await lifecycle_manager.register_agent(
        agent_id=agent.agent_id,
        agent_type="worker",
        spawn_permission=SpawnPermission.UNLIMITED,
    )

    # Use the agent
    result = await agent.process("Hello, World!")
    print(f"Result: {result}")

    # Cleanup
    await lifecycle_manager.unregister_agent(agent.agent_id)

if __name__ == "__main__":
    asyncio.run(main())
```

Run it:

```bash
python my_first_agent.py
```

Expected output:
```
Processing task: Hello, World!
Result: {'status': 'completed', 'task': 'Hello, World!', 'result': 'Processed: Hello, World!'}
```

## 🔄 Multi-Agent Communication

Create `multi_agent_example.py`:

```python
import asyncio
from uuid import uuid4
from agentic.core.base_agent import BaseAgent
from agentic.communication.message_bus import MessageBus
from agentic.communication.a2a_protocol import (
    A2AMessage,
    MessageType,
    AgentIdentifier,
)

class CoordinatorAgent(BaseAgent):
    async def _build_state_graph(self):
        from langgraph.graph import StateGraph
        workflow = StateGraph(dict)
        workflow.add_node("coordinate", lambda x: x)
        workflow.set_entry_point("coordinate")
        workflow.set_finish_point("coordinate")
        return workflow

    async def send_task(self, worker_id: uuid4, task: str):
        """Send a task to a worker agent."""
        message = A2AMessage(
            sender=AgentIdentifier(id=self.agent_id, type="coordinator"),
            recipient=AgentIdentifier(id=worker_id, type="worker"),
            message_type=MessageType.DELEGATE,
            payload={"task": task},
        )

        # Send via message bus
        message_bus = MessageBus()
        await message_bus.send_message(message)

# See EXAMPLES.md for complete multi-agent examples
```

## 🧪 Running Tests

```bash
# Run all tests
pytest

# Run specific test module
pytest tests/test_communication_system.py -v

# Run with coverage
pytest --cov=src tests/

# Run tests matching pattern
pytest -k "test_agent" -v
```

## 📚 Next Steps

Now that you have a working agent, explore:

1. **[Agent Development](AGENT_DEVELOPMENT.md)** - Build sophisticated agents
2. **[A2A Protocol](A2A_PROTOCOL.md)** - Learn inter-agent communication
3. **[Examples](EXAMPLES.md)** - See real-world implementations
4. **[Testing Guide](TESTING.md)** - Write comprehensive tests
5. **[Architecture](ARCHITECTURE.md)** - Understand system design

## 🔍 Common Issues

### Import Errors

```bash
# Make sure you're in the project root
cd /path/to/agentic_ai_framework

# Ensure PYTHONPATH includes project root
export PYTHONPATH="${PYTHONPATH}:$(pwd)"
```

### Test Failures

```bash
# Install test dependencies
pip install pytest pytest-asyncio pytest-timeout pytest-cov

# Clear pytest cache
pytest --cache-clear
```

### LLM Connection Issues

Check your `.env` file has the correct API key and the service is accessible.

## 💡 Quick Tips

- **Use async/await**: All agent methods are asynchronous
- **Test frequently**: Run `pytest` after changes
- **Check logs**: Set `LOG_LEVEL=DEBUG` for detailed output
- **Read examples**: The `tests/` directory has many usage patterns

## 🆘 Getting Help

- **Documentation**: See [INDEX.md](INDEX.md) for all guides
- **Examples**: Check [EXAMPLES.md](EXAMPLES.md)
- **Troubleshooting**: Visit [TROUBLESHOOTING.md](TROUBLESHOOTING.md)
- **Issues**: [GitHub Issues](https://github.com/yourusername/agentic_ai_framework/issues)

---

**Ready to build?** Continue to [Agent Development Guide](AGENT_DEVELOPMENT.md) →
