# Quick Start Guide

Get up and running with the Agentic AI Framework in minutes.

## Installation

### Basic Installation

```bash
pip install agentic-ai-framework
```

### With Optional Dependencies

```bash
# For RAG with OpenAI embeddings
pip install agentic-ai-framework[openai,chromadb]

# For HuggingFace (free, local) embeddings
pip install agentic-ai-framework[huggingface,chromadb]

# With storage backends
pip install agentic-ai-framework[redis,postgres]

# Install everything
pip install agentic-ai-framework[all]
```

### From Source

```bash
git clone https://github.com/yourusername/agentic-ai-framework.git
cd agentic-ai-framework
pip install -e ".[all]"
```

## Quick Examples

### 1. Create a Simple Agent

```python
import asyncio
from agentic import BaseAgent, AgentConfig

async def main():
    # Create agent config
    config = AgentConfig(
        name="my_assistant",
        model="gpt-4",
        capabilities=["chat", "analysis"],
    )

    # Create and initialize agent
    agent = BaseAgent(config)
    await agent.initialize()

    # Use the agent
    result = await agent.run("Hello, how can you help me?")
    print(result)

asyncio.run(main())
```

### 2. Document Q&A with RAG

```python
import asyncio
from agentic.memory import DocumentQA

async def my_llm(context: str, query: str) -> str:
    """Your LLM callback - integrate with OpenAI, Anthropic, etc."""
    # Example with OpenAI
    from openai import AsyncOpenAI
    client = AsyncOpenAI()

    response = await client.chat.completions.create(
        model="gpt-4",
        messages=[
            {"role": "system", "content": f"Answer based on this context:\n{context}"},
            {"role": "user", "content": query},
        ]
    )
    return response.choices[0].message.content

async def main():
    # Create Document Q&A
    qa = DocumentQA(embedding_provider="openai")

    # Add documents
    await qa.add_document("path/to/document.txt")
    await qa.add_text("Some additional content...", source="manual")

    # Ask questions
    answer = await qa.ask("What is the main topic?", llm_callback=my_llm)
    print(answer)

asyncio.run(main())
```

### 3. Full RAG Pipeline

```python
import asyncio
from agentic.memory import RAGPipeline, RAGConfig

async def main():
    # Configure the pipeline
    config = RAGConfig(
        embedding_provider="openai",
        embedding_model="text-embedding-3-small",
        vector_store_type="chroma",
        chunk_size=512,
        top_k=5,
    )

    # Initialize
    rag = RAGPipeline(config)
    await rag.initialize()

    # Ingest documents
    await rag.ingest_file("document1.txt")
    await rag.ingest_file("document2.pdf")
    await rag.ingest_text("Some additional content...", {"source": "manual"})

    # Query (without LLM - returns formatted context)
    response = await rag.query("What are the key points?")
    print(response.answer)
    print(f"Sources: {response.sources}")

    # Query with LLM callback
    async def my_llm(context, query):
        # Your LLM integration here
        return f"Based on context: {context[:100]}..."

    response = await rag.query("Summarize the documents", llm_callback=my_llm)
    print(response.answer)

asyncio.run(main())
```

### 4. Multi-Agent Communication

```python
import asyncio
from agentic import BaseAgent, AgentConfig
from agentic.communication import MessageBus, get_message_bus

async def main():
    # Get message bus
    bus = get_message_bus()

    # Create agents
    agent1 = BaseAgent(AgentConfig(name="agent1"))
    agent2 = BaseAgent(AgentConfig(name="agent2"))

    await agent1.initialize()
    await agent2.initialize()

    # Register agents with the bus
    await bus.register_agent("agent1")
    await bus.register_agent("agent2")

    # Send messages between agents
    message = A2AMessage(
        sender="agent1",
        receiver="agent2",
        content="Hello from agent1!",
    )
    await bus.send_message(message)

asyncio.run(main())
```

### 5. Memory Management

```python
import asyncio
from agentic.memory import (
    MemoryManager,
    create_working_memory,
    create_semantic_memory,
)

async def main():
    # Create memory manager
    memory = MemoryManager(agent_id="my_agent")
    await memory.initialize()

    # Store different types of memories
    await memory.store(
        content="User asked about weather",
        memory_type="working",
        importance="medium",
    )

    await memory.store(
        content="User prefers detailed explanations",
        memory_type="semantic",
        importance="high",
    )

    # Retrieve context
    context = await memory.get_context(limit=10)
    print(context)

    # Search memories
    results = await memory.search("weather")
    for result in results:
        print(f"Found: {result.content}")

asyncio.run(main())
```

## Using with Docker

### Development Environment

```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f app

# Run tests
docker-compose exec app pytest tests/
```

### Services Available

| Service | Port | Description |
|---------|------|-------------|
| app | 8000 | Main application |
| redis | 6379 | Working memory storage |
| postgres | 5432 | Persistent storage |
| chromadb | 8001 | Vector store |

## Environment Variables

Create a `.env` file:

```env
# LLM API Keys
OPENAI_API_KEY=sk-...
ANTHROPIC_API_KEY=sk-ant-...

# Storage
REDIS_URL=redis://localhost:6379/0
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/agentic

# Observability
OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317
LOG_LEVEL=INFO
```

## Next Steps

- [Architecture Overview](./ARCHITECTURE.md)
- [RAG Pipeline Guide](./RAG_PIPELINE.md)
- [Storage Backends](./STORAGE_BACKENDS.md)
- [API Reference](./API_REFERENCE.md)
- [Examples](./EXAMPLES.md)

## Getting Help

- [Troubleshooting](./TROUBLESHOOTING.md)
- [GitHub Issues](https://github.com/yourusername/agentic-ai-framework/issues)
- [Documentation](https://agentic-ai-framework.readthedocs.io)
