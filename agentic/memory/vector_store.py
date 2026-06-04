"""
Vector store integration for memory system.

Supports multiple vector databases:
- ChromaDB
- Qdrant
- Pinecone
- Weaviate
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Tuple

from pydantic import BaseModel, Field

from config.settings import get_settings
from agentic.memory.base_memory import MemoryEntry


class VectorStoreConfig(BaseModel):
    """Configuration for vector store."""

    collection_name: str = Field(default="agent_memories")
    dimension: int = Field(default=1536)  # OpenAI ada-002 dimension
    distance_metric: str = Field(default="cosine")
    metadata: Dict[str, Any] = Field(default_factory=dict)


class VectorSearchResult(BaseModel):
    """Result from vector search."""

    id: str
    score: float
    metadata: Dict[str, Any] = Field(default_factory=dict)


class BaseVectorStore(ABC):
    """Abstract base class for vector stores."""

    @abstractmethod
    async def initialize(self) -> None:
        """Initialize the vector store."""
        pass

    @abstractmethod
    async def add(
        self,
        ids: List[str],
        embeddings: List[List[float]],
        metadatas: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        """Add vectors to the store."""
        pass

    @abstractmethod
    async def search(
        self,
        query_embedding: List[float],
        where: Optional[Dict[str, Any]] = None,
        limit: int = 10,
    ) -> List[VectorSearchResult]:
        """Search for similar vectors."""
        pass

    @abstractmethod
    async def delete(self, ids: List[str]) -> None:
        """Delete vectors by IDs."""
        pass

    @abstractmethod
    async def update(
        self,
        id: str,
        embedding: Optional[List[float]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Update a vector."""
        pass


class ChromaVectorStore(BaseVectorStore):
    """ChromaDB vector store implementation."""

    def __init__(self, config: VectorStoreConfig):
        self.config = config
        self.client = None
        self.collection = None

    async def initialize(self) -> None:
        """Initialize ChromaDB."""
        try:
            import chromadb

            settings = get_settings()

            # Use the new ChromaDB API (PersistentClient instead of Client with Settings)
            self.client = chromadb.PersistentClient(
                path=settings.vector_store_path,
            )

            # Get or create collection
            self.collection = self.client.get_or_create_collection(
                name=self.config.collection_name,
                metadata={"hnsw:space": self.config.distance_metric},
            )

        except ImportError:
            raise ImportError("chromadb not installed. Install with: pip install chromadb")

    async def add(
        self,
        ids: List[str],
        embeddings: List[List[float]],
        metadatas: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        """Add vectors to ChromaDB."""
        if not self.collection:
            await self.initialize()

        # ChromaDB requires documents (text) for each embedding
        documents = [str(meta.get("content", "")) for meta in (metadatas or [])]

        self.collection.add(
            ids=ids,
            embeddings=embeddings,
            metadatas=metadatas,
            documents=documents,
        )

    async def search(
        self,
        query_embedding: List[float],
        limit: int = 10,
        where: Optional[Dict[str, Any]] = None,
    ) -> List[VectorSearchResult]:
        """Search ChromaDB."""
        if not self.collection:
            await self.initialize()

        results = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=limit,
            where=where,
        )

        # Convert to VectorSearchResult
        search_results = []
        if results["ids"] and len(results["ids"]) > 0:
            for i, id in enumerate(results["ids"][0]):
                search_results.append(
                    VectorSearchResult(
                        id=id,
                        score=1.0 - results["distances"][0][i],  # Convert distance to similarity
                        metadata=results["metadatas"][0][i] if results["metadatas"] else {},
                    )
                )

        return search_results

    async def delete(self, ids: List[str]) -> None:
        """Delete from ChromaDB."""
        if not self.collection:
            await self.initialize()

        self.collection.delete(ids=ids)

    async def update(
        self,
        id: str,
        embedding: Optional[List[float]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Update in ChromaDB."""
        if not self.collection:
            await self.initialize()

        update_kwargs = {"ids": [id]}

        if embedding:
            update_kwargs["embeddings"] = [embedding]
        if metadata:
            update_kwargs["metadatas"] = [metadata]
            update_kwargs["documents"] = [str(metadata.get("content", ""))]

        self.collection.update(**update_kwargs)


class QdrantVectorStore(BaseVectorStore):
    """Qdrant vector store implementation."""

    def __init__(self, config: VectorStoreConfig):
        self.config = config
        self.client = None

    async def initialize(self) -> None:
        """Initialize Qdrant."""
        try:
            from qdrant_client import QdrantClient
            from qdrant_client.models import Distance, VectorParams

            settings = get_settings()

            self.client = QdrantClient(
                host=settings.qdrant_host,
                port=settings.qdrant_port,
            )

            # Create collection if it doesn't exist
            collections = self.client.get_collections().collections
            collection_names = [c.name for c in collections]

            if self.config.collection_name not in collection_names:
                self.client.create_collection(
                    collection_name=self.config.collection_name,
                    vectors_config=VectorParams(
                        size=self.config.dimension,
                        distance=Distance.COSINE,
                    ),
                )

        except ImportError:
            raise ImportError("qdrant-client not installed. Install with: pip install qdrant-client")

    async def add(
        self,
        ids: List[str],
        embeddings: List[List[float]],
        metadatas: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        """Add vectors to Qdrant."""
        if not self.client:
            await self.initialize()

        from qdrant_client.models import PointStruct

        points = [
            PointStruct(
                id=id,
                vector=embedding,
                payload=metadata or {},
            )
            for id, embedding, metadata in zip(ids, embeddings, metadatas or [{}] * len(ids))
        ]

        self.client.upsert(
            collection_name=self.config.collection_name,
            points=points,
        )

    async def search(
        self,
        query_embedding: List[float],
        limit: int = 10,
        filter_dict: Optional[Dict[str, Any]] = None,
    ) -> List[VectorSearchResult]:
        """Search Qdrant."""
        if not self.client:
            await self.initialize()

        from qdrant_client.models import Filter, FieldCondition, MatchValue

        # Build filter
        query_filter = None
        if filter_dict:
            conditions = [
                FieldCondition(key=k, match=MatchValue(value=v))
                for k, v in filter_dict.items()
            ]
            query_filter = Filter(must=conditions)

        results = self.client.search(
            collection_name=self.config.collection_name,
            query_vector=query_embedding,
            limit=limit,
            query_filter=query_filter,
        )

        return [
            VectorSearchResult(
                id=str(result.id),
                score=result.score,
                metadata=result.payload or {},
            )
            for result in results
        ]

    async def delete(self, ids: List[str]) -> None:
        """Delete from Qdrant."""
        if not self.client:
            await self.initialize()

        self.client.delete(
            collection_name=self.config.collection_name,
            points_selector=ids,
        )

    async def update(
        self,
        id: str,
        embedding: Optional[List[float]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Update in Qdrant."""
        # Qdrant upsert handles updates
        if embedding and metadata:
            await self.add([id], [embedding], [metadata])


def create_vector_store(store_type: str, config: Optional[VectorStoreConfig] = None) -> BaseVectorStore:
    """
    Factory function to create a vector store.

    Args:
        store_type: Type of vector store (chroma, qdrant, pinecone, weaviate)
        config: Configuration for the vector store

    Returns:
        Vector store instance
    """
    if config is None:
        config = VectorStoreConfig()

    store_type = store_type.lower()

    if store_type == "chroma":
        return ChromaVectorStore(config)
    elif store_type == "qdrant":
        return QdrantVectorStore(config)
    # elif store_type == "pinecone":
    #     return PineconeVectorStore(config)
    # elif store_type == "weaviate":
    #     return WeaviateVectorStore(config)
    else:
        raise ValueError(f"Unknown vector store type: {store_type}")
