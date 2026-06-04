"""
Memory system module with RAG and vector store support.

Components:
- Core memory types (Working, Semantic, Episodic, Shared)
- Vector stores (Chroma, Qdrant)
- Embedding models (OpenAI, HuggingFace, Cohere)
- Document chunking strategies
- RAG pipeline for Document Q&A
"""

from agentic.memory.base_memory import (
    BaseMemory,
    MemoryEntry,
    MemoryImportance,
    MemoryQuery,
    MemorySearchResult,
    MemoryType,
)
from agentic.memory.episodic_memory import EpisodicMemory
from agentic.memory.memory_manager import MemoryManager
from agentic.memory.semantic_memory import SemanticMemory
from agentic.memory.shared_memory import SharedMemory
from agentic.memory.working_memory import WorkingMemory
from agentic.memory.factory import (
    create_working_memory,
    create_shared_memory,
    create_semantic_memory,
    create_episodic_memory,
    create_all_memories,
)

# Vector store components
from agentic.memory.vector_store import (
    BaseVectorStore,
    VectorStoreConfig,
    VectorSearchResult,
    create_vector_store,
)

# Embedding model components
from agentic.memory.embeddings import (
    BaseEmbeddingModel,
    EmbeddingConfig,
    OpenAIEmbedding,
    HuggingFaceEmbedding,
    CohereEmbedding,
    MockEmbedding,
    create_embedding_model,
)

# Document chunking components
from agentic.memory.chunker import (
    Chunk,
    ChunkerConfig,
    BaseChunker,
    FixedSizeChunker,
    SentenceChunker,
    RecursiveChunker,
    ParagraphChunker,
    create_chunker,
    chunk_text,
)

# RAG pipeline components
from agentic.memory.rag import (
    RAGConfig,
    RAGPipeline,
    RAGResponse,
    RetrievedContext,
    DocumentQA,
    create_rag_pipeline,
)

__all__ = [
    # Core memory types
    "BaseMemory",
    "MemoryEntry",
    "MemoryType",
    "MemoryImportance",
    "MemoryQuery",
    "MemorySearchResult",
    "EpisodicMemory",
    "SemanticMemory",
    "WorkingMemory",
    "SharedMemory",
    "MemoryManager",
    # Memory factory functions
    "create_working_memory",
    "create_shared_memory",
    "create_semantic_memory",
    "create_episodic_memory",
    "create_all_memories",
    # Vector store
    "BaseVectorStore",
    "VectorStoreConfig",
    "VectorSearchResult",
    "create_vector_store",
    # Embedding models
    "BaseEmbeddingModel",
    "EmbeddingConfig",
    "OpenAIEmbedding",
    "HuggingFaceEmbedding",
    "CohereEmbedding",
    "MockEmbedding",
    "create_embedding_model",
    # Document chunking
    "Chunk",
    "ChunkerConfig",
    "BaseChunker",
    "FixedSizeChunker",
    "SentenceChunker",
    "RecursiveChunker",
    "ParagraphChunker",
    "create_chunker",
    "chunk_text",
    # RAG pipeline
    "RAGConfig",
    "RAGPipeline",
    "RAGResponse",
    "RetrievedContext",
    "DocumentQA",
    "create_rag_pipeline",
]
