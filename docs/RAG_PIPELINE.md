# RAG Pipeline and Vector Stores

This document covers the Retrieval-Augmented Generation (RAG) pipeline, vector stores, embedding models, and document chunking strategies available in the framework.

## Overview

The RAG pipeline enables Document Q&A capabilities by:
1. **Ingesting** documents (chunking text into smaller pieces)
2. **Embedding** chunks into vectors for semantic search
3. **Storing** vectors in a vector database
4. **Retrieving** relevant context based on user queries
5. **Generating** answers using an LLM with retrieved context

## Quick Start

```python
from agentic.memory import (
    RAGPipeline,
    RAGConfig,
    DocumentQA,
    create_rag_pipeline,
    create_embedding_model,
    create_vector_store,
    chunk_text,
)

# Option 1: Simple DocumentQA interface
qa = DocumentQA(embedding_provider="openai")
await qa.add_document("path/to/document.pdf")
answer = await qa.ask("What is this document about?", llm_callback=my_llm_func)

# Option 2: Full RAG pipeline with configuration
config = RAGConfig(
    embedding_provider="openai",
    embedding_model="text-embedding-3-small",
    vector_store_type="chroma",
    chunk_size=512,
    top_k=5,
)
rag = RAGPipeline(config)
await rag.initialize()
await rag.ingest_file("document.txt")
response = await rag.query("What are the key points?", llm_callback=my_llm_func)
print(response.answer)
print(response.sources)
```

## Components

### 1. Embedding Models

Embedding models convert text into numerical vectors for semantic similarity search.

#### Supported Providers

| Provider | Model | Dimensions | Notes |
|----------|-------|------------|-------|
| OpenAI | text-embedding-3-small | 1536 | Best quality, requires API key |
| OpenAI | text-embedding-3-large | 3072 | Higher quality, higher cost |
| OpenAI | text-embedding-ada-002 | 1536 | Legacy model |
| HuggingFace | all-MiniLM-L6-v2 | 384 | Free, local, fast |
| HuggingFace | all-mpnet-base-v2 | 768 | Free, local, better quality |
| Cohere | embed-english-v3.0 | 1024 | Good quality, requires API key |
| Mock | N/A | 384 | For testing only |

#### Usage

```python
from agentic.memory import create_embedding_model, EmbeddingConfig

# OpenAI embeddings (requires OPENAI_API_KEY env var)
model = create_embedding_model("openai")
embedding = await model.embed("Hello world")
embeddings = await model.embed_batch(["Text 1", "Text 2", "Text 3"])

# HuggingFace (free, local)
model = create_embedding_model("huggingface", EmbeddingConfig(
    model_name="all-MiniLM-L6-v2",
    dimension=384,
))

# Mock for testing
model = create_embedding_model("mock")
```

#### Configuration

```python
from agentic.memory import EmbeddingConfig

config = EmbeddingConfig(
    model_name="text-embedding-3-small",  # Model identifier
    dimension=1536,                        # Vector dimensions
    batch_size=100,                        # Batch size for embed_batch()
    max_retries=3,                         # API retry count
    api_key="sk-...",                      # Optional, overrides env var
    api_base="https://...",                # Optional custom endpoint
    cache_embeddings=True,                 # Cache embeddings in memory
)
```

### 2. Vector Stores

Vector stores enable fast semantic similarity search over embeddings.

#### Supported Stores

| Store | Use Case | Notes |
|-------|----------|-------|
| ChromaDB | Development, small datasets | In-memory or persistent, easy setup |
| Qdrant | Production, large datasets | High performance, distributed |

#### Usage

```python
from agentic.memory import create_vector_store, VectorStoreConfig

# ChromaDB (simple setup)
store = create_vector_store("chroma", VectorStoreConfig(
    collection_name="my_documents",
    dimension=1536,
))
await store.initialize()

# Qdrant (production)
store = create_vector_store("qdrant", VectorStoreConfig(
    collection_name="my_documents",
    dimension=1536,
    host="localhost",
    port=6333,
))
await store.initialize()

# Add vectors
await store.add(
    ids=["doc1", "doc2"],
    embeddings=[[0.1, 0.2, ...], [0.3, 0.4, ...]],
    metadatas=[{"source": "file1.txt"}, {"source": "file2.txt"}],
)

# Search
results = await store.search(
    query_embedding=[0.1, 0.2, ...],
    limit=5,
    filter_dict={"source": "file1.txt"},  # Optional metadata filter
)

for result in results:
    print(f"ID: {result.id}, Score: {result.score}")
```

#### Configuration

```python
from agentic.memory import VectorStoreConfig

config = VectorStoreConfig(
    collection_name="documents",  # Collection/index name
    dimension=1536,               # Vector dimensions
    host="localhost",             # Qdrant host
    port=6333,                    # Qdrant port
    persist_directory="./data",   # ChromaDB persistence path
)
```

### 3. Document Chunking

Chunkers split documents into smaller pieces for embedding and retrieval.

#### Strategies

| Strategy | Description | Best For |
|----------|-------------|----------|
| `fixed` | Fixed-size character chunks | Simple use cases |
| `sentence` | Groups sentences to target size | Articles, prose |
| `recursive` | Tries larger separators first | Code, mixed content |
| `paragraph` | Preserves paragraph structure | Reports, documentation |

#### Usage

```python
from agentic.memory import create_chunker, chunk_text, ChunkerConfig

# Quick chunking
chunks = chunk_text(
    text="Your long document text...",
    chunk_size=512,
    chunk_overlap=50,
    strategy="recursive",
)

# Custom chunker
config = ChunkerConfig(
    chunk_size=512,
    chunk_overlap=50,
    min_chunk_size=100,
    max_chunk_size=2000,
    separators=["\n\n", "\n", ". ", "! ", "? ", "; ", ", ", " "],
)
chunker = create_chunker("recursive", config)
chunks = chunker.chunk(text, metadata={"source": "doc.txt"})

for chunk in chunks:
    print(f"Chunk {chunk.chunk_index}: {len(chunk.content)} chars")
    print(f"  Metadata: {chunk.metadata}")
```

#### Configuration

```python
from agentic.memory import ChunkerConfig

config = ChunkerConfig(
    chunk_size=512,        # Target chunk size in characters
    chunk_overlap=50,      # Overlap between chunks
    min_chunk_size=100,    # Minimum chunk size
    max_chunk_size=2000,   # Maximum chunk size
    separators=[           # Separators for recursive splitting
        "\n\n", "\n", ". ", "! ", "? ", "; ", ", ", " "
    ],
    include_metadata=True,  # Include metadata in chunks
    include_position=True,  # Include position info
)
```

### 4. RAG Pipeline

The RAG pipeline combines all components for end-to-end document Q&A.

#### Usage

```python
from agentic.memory import RAGPipeline, RAGConfig

# Configuration
config = RAGConfig(
    # Chunking
    chunk_size=512,
    chunk_overlap=50,
    chunking_strategy="recursive",

    # Embeddings
    embedding_provider="openai",
    embedding_model="text-embedding-3-small",

    # Vector store
    vector_store_type="chroma",
    collection_name="documents",

    # Retrieval
    top_k=5,
    min_relevance_score=0.5,

    # Response
    include_sources=True,
    max_context_length=4000,
)

# Initialize
rag = RAGPipeline(config)
await rag.initialize()

# Ingest documents
await rag.ingest_text("Document content here...", {"source": "manual"})
await rag.ingest_file("/path/to/document.txt")
await rag.ingest_documents([
    {"content": "Doc 1...", "source": "file1.txt"},
    {"content": "Doc 2...", "source": "file2.txt"},
])

# Query with LLM
async def my_llm(context: str, query: str) -> str:
    # Call your LLM here
    return await openai_chat(
        messages=[
            {"role": "system", "content": f"Answer based on context:\n{context}"},
            {"role": "user", "content": query},
        ]
    )

response = await rag.query("What are the main topics?", llm_callback=my_llm)

print(response.answer)
print(f"Sources: {response.sources}")
print(f"Top score: {response.metadata['top_score']}")

# Query without LLM (returns formatted context)
response = await rag.query("What topics are covered?")
print(response.answer)  # Formatted context with sources
```

#### Configuration

```python
from agentic.memory import RAGConfig

config = RAGConfig(
    # Chunking settings
    chunk_size=512,              # Target chunk size
    chunk_overlap=50,            # Overlap between chunks
    chunking_strategy="recursive", # fixed, sentence, recursive, paragraph

    # Embedding settings
    embedding_provider="openai",           # openai, huggingface, cohere, mock
    embedding_model="text-embedding-3-small",  # Model name

    # Vector store settings
    vector_store_type="chroma",   # chroma, qdrant
    collection_name="documents",  # Collection name

    # Retrieval settings
    top_k=5,                      # Number of chunks to retrieve
    min_relevance_score=0.5,      # Minimum similarity score (0-1)

    # Response settings
    include_sources=True,         # Include source info in response
    max_context_length=4000,      # Max context chars for LLM
)
```

### 5. DocumentQA (Simple Interface)

For quick setup, use the `DocumentQA` class:

```python
from agentic.memory import DocumentQA

qa = DocumentQA(
    embedding_provider="openai",
    vector_store_type="chroma",
)

# Add documents
num_chunks = await qa.add_document("/path/to/doc.txt")
num_chunks = await qa.add_text("Some text content", source="manual")

# Ask questions
answer = await qa.ask("What is this about?", llm_callback=my_llm_func)

# Get full response with sources
response = await qa.ask_with_sources("What are the key points?", llm_callback=my_llm_func)
print(response.answer)
print(response.sources)
print(response.context.chunks)
```

## Architecture

```
                    Document Q&A Workflow

    ┌─────────────────────────────────────────────────────────┐
    │                   INGESTION PHASE                        │
    └─────────────────────────────────────────────────────────┘
                              │
                              ▼
    ┌──────────────────────────────────────────────────────────┐
    │  Documents → Chunker → Chunks → Embeddings → VectorDB    │
    └──────────────────────────────────────────────────────────┘

    ┌─────────────────────────────────────────────────────────┐
    │                    QUERY PHASE                           │
    └─────────────────────────────────────────────────────────┘
                              │
                              ▼
    ┌──────────────────────────────────────────────────────────┐
    │  Query → Embed Query → Search VectorDB → Get Chunks      │
    │                         │                                 │
    │                         ▼                                 │
    │         Relevant Context + Query → LLM → Answer           │
    └──────────────────────────────────────────────────────────┘
```

### Data Flow

1. **Document → Chunks**: Documents are split into smaller pieces
2. **Chunks → Embeddings**: Each chunk is converted to a vector
3. **Embeddings → Vector Store**: Vectors are stored for search
4. **Query → Query Embedding**: User query is embedded
5. **Search → Relevant Chunks**: Find similar chunks by vector similarity
6. **Context + Query → LLM**: Generate answer from retrieved context

## Advanced Usage

### Custom Components

You can inject custom components:

```python
from agentic.memory import RAGPipeline, RAGConfig

# Custom embedding model
my_embedding = create_embedding_model("huggingface", EmbeddingConfig(
    model_name="sentence-transformers/all-mpnet-base-v2",
    dimension=768,
))

# Custom vector store
my_store = create_vector_store("qdrant", VectorStoreConfig(
    collection_name="production_docs",
    dimension=768,
    host="qdrant.example.com",
))
await my_store.initialize()

# Custom chunker
my_chunker = create_chunker("paragraph", ChunkerConfig(
    chunk_size=1000,
    chunk_overlap=100,
))

# Use with RAG pipeline
rag = RAGPipeline(
    config=RAGConfig(),
    embedding_model=my_embedding,
    vector_store=my_store,
    chunker=my_chunker,
)
```

### Metadata Filtering

Filter retrieval by metadata:

```python
# Ingest with metadata
await rag.ingest_text(content, {
    "source": "manual",
    "category": "technical",
    "date": "2024-01-15",
})

# Query with filter
response = await rag.query(
    "What are the technical specifications?",
    filter_dict={"category": "technical"},
)
```

### Hybrid Search

Combine with traditional memory for context:

```python
from agentic.memory import MemoryManager, RAGPipeline

# RAG for documents
rag = RAGPipeline(config)
await rag.initialize()

# Memory for conversation
memory_manager = MemoryManager(agent_id="assistant")
await memory_manager.initialize()

# Build combined context
doc_context = await rag.retrieve("user query")
conv_context = await memory_manager.get_context(limit=10)

full_context = f"""
Relevant Documents:
{doc_context.to_text()}

Recent Conversation:
{conv_context}
"""
```

## Installation Requirements

### Base (Chunking + Mock)
No additional dependencies - uses built-in modules.

### OpenAI Embeddings
```bash
pip install openai
```
Set `OPENAI_API_KEY` environment variable.

### HuggingFace Embeddings
```bash
pip install sentence-transformers
```
No API key required, runs locally.

### ChromaDB Vector Store
```bash
pip install chromadb
```

### Qdrant Vector Store
```bash
pip install qdrant-client
```

### Full Installation
```bash
pip install openai sentence-transformers chromadb qdrant-client
```

## Best Practices

### Chunk Size
- **512-1024**: Good for most use cases
- **256-512**: Better for short-form content
- **1024-2000**: Better for long-form documents

### Overlap
- **50-100**: Standard overlap
- **100-200**: Better context continuity for complex documents

### Top K
- **3-5**: Precise, less noise
- **5-10**: More context, may include less relevant results
- **10+**: Comprehensive but may dilute relevance

### Embedding Models
- **OpenAI**: Best quality, cost per request
- **HuggingFace**: Free, local, good for cost-sensitive apps
- **Cohere**: Good alternative to OpenAI

## Troubleshooting

### No Results Returned
```python
# Lower the minimum relevance score
config = RAGConfig(min_relevance_score=0.3)

# Increase top_k
config = RAGConfig(top_k=10)

# Check if documents were ingested
stats = await rag.get_stats()
print(stats)
```

### Out of Context Length
```python
# Reduce max context length
config = RAGConfig(max_context_length=2000)

# Use smaller chunks
config = RAGConfig(chunk_size=256)
```

### Slow Performance
```python
# Use local embeddings
config = RAGConfig(embedding_provider="huggingface")

# Reduce batch size for memory
embedding_config = EmbeddingConfig(batch_size=50)

# Use persistent vector store
config = VectorStoreConfig(persist_directory="./vector_cache")
```

## See Also

- [STORAGE_BACKENDS.md](./STORAGE_BACKENDS.md) - Redis and PostgreSQL backends
- [MEMORY_AND_KNOWLEDGE.md](./MEMORY_AND_KNOWLEDGE.md) - Memory system overview
- [EXAMPLES.md](./EXAMPLES.md) - Code examples
