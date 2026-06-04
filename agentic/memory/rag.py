"""
RAG (Retrieval-Augmented Generation) Pipeline.

Provides end-to-end document Q&A capabilities:
- Document ingestion with chunking
- Embedding generation and storage
- Semantic retrieval
- Context-aware response generation
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Callable, Union
from uuid import uuid4

from pydantic import BaseModel, Field

from agentic.memory.chunker import Chunk, ChunkerConfig, create_chunker, BaseChunker
from agentic.memory.embeddings import (
    BaseEmbeddingModel,
    EmbeddingConfig,
    create_embedding_model,
)
from agentic.memory.vector_store import (
    BaseVectorStore,
    VectorStoreConfig,
    VectorSearchResult,
    create_vector_store,
)
from agentic.observability.logger import AgenticLogger


class RAGConfig(BaseModel):
    """Configuration for RAG pipeline."""

    # Chunking settings
    chunk_size: int = Field(default=512)
    chunk_overlap: int = Field(default=50)
    chunking_strategy: str = Field(default="recursive")

    # Embedding settings
    embedding_provider: str = Field(default="openai")
    embedding_model: str = Field(default="text-embedding-3-small")

    # Vector store settings
    vector_store_type: str = Field(default="chroma")
    collection_name: str = Field(default="rag_documents")

    # Retrieval settings
    top_k: int = Field(default=5)
    min_relevance_score: float = Field(default=0.5)

    # Response settings
    include_sources: bool = Field(default=True)
    max_context_length: int = Field(default=4000)


@dataclass
class RetrievedContext:
    """Context retrieved from vector store."""

    chunks: List[Chunk]
    scores: List[float]
    total_tokens: int = 0

    def to_text(self, separator: str = "\n\n---\n\n") -> str:
        """Convert chunks to text."""
        return separator.join(chunk.content for chunk in self.chunks)

    # def to_numbered_text(self) -> str:
    #     """Convert chunks to numbered text with sources."""
    #     parts = []
    #     for i, (chunk, score) in enumerate(zip(self.chunks, self.scores), 1):
    #         source = chunk.metadata.get("source", "unknown")
    #         parts.append(f"[{i}] (score: {score:.2f}, source: {source})\n{chunk.content}")
    #     return "\n\n".join(parts)
    #harani code
    def to_numbered_text(self) -> str:
        """Convert chunks to numbered text with sources."""
        parts = []
        for i, (chunk, score) in enumerate(zip(self.chunks, self.scores), 1):
            source = chunk.metadata.get("source", "unknown")
            page = chunk.metadata.get("page")
            page_info = f", Page: {page}" if page else ""
            parts.append(f"[{i}] (score: {score:.2f}, source: {source}{page_info})\n{chunk.content}")
        return "\n\n".join(parts)


@dataclass
class RAGResponse:
    """Response from RAG pipeline."""

    answer: str
    context: RetrievedContext
    query: str
    metadata: Dict[str, Any] = field(default_factory=dict)

    @property
    def sources(self) -> List[str]:
        """Get unique sources."""
        sources = set()
        for chunk in self.context.chunks:
            if "source" in chunk.metadata:
                sources.add(chunk.metadata["source"])
        return list(sources)


class RAGPipeline:
    """
    RAG Pipeline for document Q&A.

    Usage:
        # Initialize
        rag = RAGPipeline()
        await rag.initialize()

        # Ingest documents
        await rag.ingest_text("Your document content...", {"source": "doc.pdf"})
        await rag.ingest_file("/path/to/document.txt")

        # Query
        response = await rag.query("What is the main topic?")
        print(response.answer)
        print(response.sources)
    """

    def __init__(
        self,
        config: RAGConfig = None,
        embedding_model: BaseEmbeddingModel = None,
        vector_store: BaseVectorStore = None,
        chunker: BaseChunker = None,
    ):
        self.config = config or RAGConfig()
        self.logger = AgenticLogger(__name__)

        # Components (lazy-initialized)
        self._embedding_model = embedding_model
        self._vector_store = vector_store
        self._chunker = chunker

        self._initialized = False

    async def initialize(self) -> None:
        """Initialize RAG pipeline components."""
        if self._initialized:
            return

        # Initialize embedding model
        if not self._embedding_model:
            self._embedding_model = create_embedding_model(
                provider=self.config.embedding_provider,
                config=EmbeddingConfig(model_name=self.config.embedding_model),
            )

        # Initialize vector store
        if not self._vector_store:
            self._vector_store = create_vector_store(
                store_type=self.config.vector_store_type,
                config=VectorStoreConfig(
                    collection_name=self.config.collection_name,
                    dimension=self._embedding_model.dimension,
                ),
            )
            await self._vector_store.initialize()

        # Initialize chunker
        if not self._chunker:
            self._chunker = create_chunker(
                strategy=self.config.chunking_strategy,
                config=ChunkerConfig(
                    chunk_size=self.config.chunk_size,
                    chunk_overlap=self.config.chunk_overlap,
                ),
            )

        self._initialized = True
        self.logger.info("rag_pipeline_initialized")

    async def ingest_text(
        self,
        text: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> List[str]:
        """
        Ingest text into the RAG pipeline.

        Args:
            text: Text content to ingest
            metadata: Metadata to attach to chunks

        Returns:
            List of chunk IDs that were ingested
        """
        if not self._initialized:
            await self.initialize()

        metadata = metadata or {}
        metadata["ingested_at"] = datetime.utcnow().isoformat()

        # Chunk the text
        chunks = self._chunker.chunk(text, metadata)
        # print("chunks:", chunks) # List of Chunk objects
        if not chunks:
            self.logger.warning("no_chunks_created", text_length=len(text))
            return []

        # Generate embeddings
        chunk_texts = [chunk.content for chunk in chunks]
        # print("chunk_texts:", chunk_texts)#only content txets
        embeddings = await self._embedding_model.embed_batch(chunk_texts)
        # print("embeddings:", embeddings)#  List of embedding vectors number lists

        # Prepare metadata for vector store
        metadatas = []
        for chunk in chunks:
            meta = {
                **chunk.metadata,
                "chunk_id": chunk.id,
                "chunk_index": chunk.chunk_index,
                "content": chunk.content[:500],  # Store preview
            }
            metadatas.append(meta)
            # print("meta:", meta) # Metadata for each chunk

        # Store in vector store
        chunk_ids = [chunk.id for chunk in chunks]
        await self._vector_store.add(
            ids=chunk_ids,
            embeddings=embeddings,
            metadatas=metadatas,
        )
        # print("chunk_ids:", chunk_ids)  # List of chunk IDs
        self.logger.info(
            "text_ingested",
            num_chunks=len(chunks),
            text_length=len(text),
        )
        return chunk_ids

    async def ingest_file(
        self,
        file_path: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> List[str]:
        """
        Ingest a file into the RAG pipeline.

        Args:
            file_path: Path to the file
            metadata: Additional metadata

        Returns:
            List of chunk IDs
        """
        import os

        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")

        # Read file content
        with open(file_path, "r", encoding="utf-8") as f:
            text = f.read()

        # Add file metadata
        file_metadata = metadata or {}
        file_metadata.update({
            "source": file_path,
            "filename": os.path.basename(file_path),
            "file_size": os.path.getsize(file_path),
        })

        return await self.ingest_text(text, file_metadata)

    async def ingest_documents(
        self,
        documents: List[Dict[str, Any]],
        content_key: str = "content",
    ) -> List[str]:
        """
        Ingest multiple documents.

        Args:
            documents: List of documents with content and metadata
            content_key: Key for content in document dict

        Returns:
            List of all chunk IDs
        """
        all_chunk_ids = []

        for doc in documents:
            content = doc.get(content_key, "")
            metadata = {k: v for k, v in doc.items() if k != content_key}

            chunk_ids = await self.ingest_text(content, metadata)
            all_chunk_ids.extend(chunk_ids)

        return all_chunk_ids

    async def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
        filter_dict: Optional[Dict[str, Any]] = None,
    ) -> RetrievedContext:
        """
        Retrieve relevant context for a query.

        Args:
            query: The query text
            top_k: Number of results to return
            filter_dict: Metadata filters

        Returns:
            Retrieved context with chunks and scores
        """
        if not self._initialized:
            await self.initialize()

        top_k = top_k or self.config.top_k
        print("Retrieving context for query:", top_k, query, filter_dict)
        # Generate query embedding
        query_embedding = await self._embedding_model.embed(query)
        print("query_embedding:", query_embedding)
        # Search vector store
        results = await self._vector_store.search(
            query_embedding=query_embedding,
            limit=top_k,
            filter_dict=filter_dict,
        )
        # Filter by minimum relevance
        results = [
            r for r in results
            if r.score >= self.config.min_relevance_score
        ]

        # Convert to chunks
        chunks = []
        scores = []

        for result in results:
            chunk = Chunk(
                id=result.id,
                content=result.metadata.get("content", ""),
                metadata=result.metadata,
                chunk_index=result.metadata.get("chunk_index", 0),
            )
            chunks.append(chunk)
            scores.append(result.score)

        # Limit context length
        total_length = 0
        limited_chunks = []
        limited_scores = []

        for chunk, score in zip(chunks, scores):
            if total_length + len(chunk.content) > self.config.max_context_length:
                break
            limited_chunks.append(chunk)
            limited_scores.append(score)
            total_length += len(chunk.content)

        self.logger.info(
            "context_retrieved",
            query_length=len(query),
            num_results=len(limited_chunks),
        )

        return RetrievedContext(
            chunks=limited_chunks,
            scores=limited_scores,
            total_tokens=total_length // 4,  # Rough estimate
        )

    async def query(
        self,
        query: str,
        llm_callback: Optional[Callable[[str, str], str]] = None,
        top_k: Optional[int] = None,
        filter_dict: Optional[Dict[str, Any]] = None,
        system_prompt: Optional[str] = None,
    ) -> RAGResponse:
        """
        Query the RAG pipeline.

        Args:
            query: User's question
            llm_callback: Async function(context, query) -> answer
            top_k: Number of context chunks
            filter_dict: Metadata filters
            system_prompt: Custom system prompt

        Returns:
            RAG response with answer and sources
        """
        # Retrieve context
        context = await self.retrieve(query, top_k, filter_dict)
        if not context.chunks:
            return RAGResponse(
                answer="I couldn't find any relevant information to answer your question.",
                context=context,
                query=query,
                metadata={"no_context": True},
            )

        # Generate answer
        if llm_callback:
            context_text = context.to_text()
            answer = await llm_callback(context_text, query)
        else:
            # Return context without LLM generation
            answer = self._format_context_as_answer(context, query)

        response = RAGResponse(
            answer=answer,
            context=context,
            query=query,
            metadata={
                "num_chunks": len(context.chunks),
                "top_score": context.scores[0] if context.scores else 0,
            },
        )

        self.logger.info(
            "query_completed",
            query_length=len(query),
            num_sources=len(response.sources),
        )

        return response

    def _format_context_as_answer(
        self,
        context: RetrievedContext,
        query: str,
    ) -> str:
        """Format context as a basic answer (when no LLM is provided)."""
        parts = [f"Based on the retrieved context for: '{query}'\n"]

        for i, (chunk, score) in enumerate(zip(context.chunks, context.scores), 1):
            source = chunk.metadata.get("source", "unknown")
            parts.append(f"\n**[{i}]** (relevance: {score:.2f}, source: {source})")
            parts.append(chunk.content[:500])
            if len(chunk.content) > 500:
                parts.append("...")

        return "\n".join(parts)

    async def delete_by_source(self, source: str) -> int:
        """Delete all chunks from a specific source."""
        if not self._initialized:
            await self.initialize()

        # This requires iteration - vector stores don't support metadata-based deletion
        # For now, log a warning
        self.logger.warning(
            "delete_by_source_not_fully_supported",
            source=source,
        )
        return 0

    async def get_stats(self) -> Dict[str, Any]:
        """Get pipeline statistics."""
        return {
            "initialized": self._initialized,
            "config": self.config.model_dump(),
            "embedding_dimension": self._embedding_model.dimension if self._embedding_model else None,
        }


# Convenience function for quick setup
async def create_rag_pipeline(
    embedding_provider: str = "openai",
    vector_store_type: str = "chroma",
    collection_name: str = "documents",
    chunk_size: int = 512,
) -> RAGPipeline:
    """
    Create and initialize a RAG pipeline.

    Args:
        embedding_provider: Embedding provider (openai, huggingface, mock)
        vector_store_type: Vector store type (chroma, qdrant)
        collection_name: Name for the vector collection
        chunk_size: Target chunk size

    Returns:
        Initialized RAG pipeline

    Example:
        >>> rag = await create_rag_pipeline(embedding_provider="huggingface")
        >>> await rag.ingest_file("document.txt")
        >>> response = await rag.query("What is the main topic?")
    """
    config = RAGConfig(
        embedding_provider=embedding_provider,
        vector_store_type=vector_store_type,
        collection_name=collection_name,
        chunk_size=chunk_size,
    )

    pipeline = RAGPipeline(config)
    await pipeline.initialize()

    return pipeline


# Simple document Q&A class for ease of use
class DocumentQA:
    """
    Simple Document Q&A interface.

    Usage:
        qa = DocumentQA()
        await qa.add_document("path/to/doc.txt")
        answer = await qa.ask("What is this about?", llm_callback=my_llm_func)
    """

    def __init__(
        self,
        embedding_provider: str = "openai",
        vector_store_type: str = "chroma",
    ):
        self._pipeline: Optional[RAGPipeline] = None
        self._embedding_provider = embedding_provider
        self._vector_store_type = vector_store_type

    async def _ensure_initialized(self):
        if not self._pipeline:
            self._pipeline = await create_rag_pipeline(
                embedding_provider=self._embedding_provider,
                vector_store_type=self._vector_store_type,
            )

    async def add_document(
        self,
        file_path: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> int:
        """Add a document. Returns number of chunks created."""
        await self._ensure_initialized()
        chunk_ids = await self._pipeline.ingest_file(file_path, metadata)
        return len(chunk_ids)

    async def add_text(
        self,
        text: str,
        source: str = "manual",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> int:
        """Add text directly. Returns number of chunks created."""
        await self._ensure_initialized()
        meta = metadata or {}
        meta["source"] = source
        chunk_ids = await self._pipeline.ingest_text(text, meta)
        return len(chunk_ids)

    async def ask(
        self,
        question: str,
        llm_callback: Optional[Callable] = None,
    ) -> str:
        """Ask a question. Returns the answer."""
        await self._ensure_initialized()
        response = await self._pipeline.query(question, llm_callback)
        return response.answer

    async def ask_with_sources(
        self,
        question: str,
        llm_callback: Optional[Callable] = None,
    ) -> RAGResponse:
        """Ask a question with full response including sources."""
        await self._ensure_initialized()
        return await self._pipeline.query(question, llm_callback)
