"""
Embedding model integration for vector search.

Supports multiple embedding providers:
- OpenAI (ada-002, text-embedding-3-small/large)
- HuggingFace/Sentence Transformers
- Cohere
- Local/Mock (for testing)
"""

from abc import ABC, abstractmethod
from typing import List, Optional, Union
import hashlib

from pydantic import BaseModel, Field

from agentic.observability.logger import AgenticLogger


class EmbeddingConfig(BaseModel):
    """Configuration for embedding models."""

    model_name: str = Field(default="text-embedding-3-small")
    dimension: int = Field(default=1536)
    batch_size: int = Field(default=100)
    max_retries: int = Field(default=3)

    # Provider-specific settings
    api_key: Optional[str] = Field(default=None)
    api_base: Optional[str] = Field(default=None)

    # Cache settings
    cache_embeddings: bool = Field(default=True)


class BaseEmbeddingModel(ABC):
    """Abstract base class for embedding models."""

    def __init__(self, config: EmbeddingConfig = None):
        self.config = config or EmbeddingConfig()
        self.logger = AgenticLogger(__name__)
        self._cache: dict = {}

    @abstractmethod
    async def embed(self, text: str) -> List[float]:
        """Generate embedding for a single text."""
        pass

    @abstractmethod
    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for multiple texts."""
        pass

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Return the embedding dimension."""
        pass

    def _cache_key(self, text: str) -> str:
        """Generate cache key for text."""
        return hashlib.md5(text.encode()).hexdigest()

    def _get_cached(self, text: str) -> Optional[List[float]]:
        """Get cached embedding if available."""
        if not self.config.cache_embeddings:
            return None
        return self._cache.get(self._cache_key(text))

    def _set_cached(self, text: str, embedding: List[float]) -> None:
        """Cache an embedding."""
        if self.config.cache_embeddings:
            self._cache[self._cache_key(text)] = embedding


class OpenAIEmbedding(BaseEmbeddingModel):
    """OpenAI embedding model."""

    DIMENSIONS = {
        "text-embedding-ada-002": 1536,
        "text-embedding-3-small": 1536,
        "text-embedding-3-large": 3072,
    }

    def __init__(self, config: EmbeddingConfig = None):
        super().__init__(config)
        self._client = None

    def _get_client(self):
        """Lazy-load OpenAI client."""
        if self._client is None:
            try:
                from openai import AsyncOpenAI
            except ImportError:
                raise ImportError(
                    "openai package not installed. Install with: pip install openai"
                )

            kwargs = {}
            if self.config.api_key:
                kwargs["api_key"] = self.config.api_key
            if self.config.api_base:
                kwargs["base_url"] = self.config.api_base

            self._client = AsyncOpenAI(**kwargs)
        return self._client

    @property
    def dimension(self) -> int:
        return self.DIMENSIONS.get(self.config.model_name, 1536)

    async def embed(self, text: str) -> List[float]:
        """Generate embedding using OpenAI."""
        cached = self._get_cached(text)
        if cached:
            return cached

        client = self._get_client()
        response = await client.embeddings.create(
            model=self.config.model_name,
            input=text,
        )

        embedding = response.data[0].embedding
        self._set_cached(text, embedding)

        self.logger.debug("openai_embedding_generated", model=self.config.model_name)
        return embedding

    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for multiple texts."""
        # Check cache first
        results = [None] * len(texts)
        uncached_indices = []
        uncached_texts = []

        for i, text in enumerate(texts):
            cached = self._get_cached(text)
            if cached:
                results[i] = cached
            else:
                uncached_indices.append(i)
                uncached_texts.append(text)

        if not uncached_texts:
            return results

        # Batch embed uncached texts
        client = self._get_client()

        # Process in batches
        for batch_start in range(0, len(uncached_texts), self.config.batch_size):
            batch_end = min(batch_start + self.config.batch_size, len(uncached_texts))
            batch = uncached_texts[batch_start:batch_end]

            response = await client.embeddings.create(
                model=self.config.model_name,
                input=batch,
            )

            for j, embedding_data in enumerate(response.data):
                idx = uncached_indices[batch_start + j]
                embedding = embedding_data.embedding
                results[idx] = embedding
                self._set_cached(texts[idx], embedding)

        self.logger.info(
            "openai_batch_embedding_generated",
            count=len(uncached_texts),
            model=self.config.model_name,
        )
        return results


class HuggingFaceEmbedding(BaseEmbeddingModel):
    """HuggingFace/Sentence Transformers embedding model."""

    def __init__(self, config: EmbeddingConfig = None):
        super().__init__(config)
        if not config:
            self.config.model_name = "all-MiniLM-L6-v2"
            self.config.dimension = 384
        self._model = None

    def _get_model(self):
        """Lazy-load sentence transformer model."""
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
            except ImportError:
                raise ImportError(
                    "sentence-transformers not installed. "
                    "Install with: pip install sentence-transformers"
                )

            self._model = SentenceTransformer(self.config.model_name)
        return self._model

    @property
    def dimension(self) -> int:
        return self.config.dimension

    async def embed(self, text: str) -> List[float]:
        """Generate embedding using sentence transformers."""
        cached = self._get_cached(text)
        if cached:
            return cached

        model = self._get_model()
        embedding = model.encode(text, convert_to_numpy=True).tolist()
        self._set_cached(text, embedding)

        self.logger.debug("huggingface_embedding_generated", model=self.config.model_name)
        return embedding

    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for multiple texts."""
        # Check cache first
        results = [None] * len(texts)
        uncached_indices = []
        uncached_texts = []

        for i, text in enumerate(texts):
            cached = self._get_cached(text)
            if cached:
                results[i] = cached
            else:
                uncached_indices.append(i)
                uncached_texts.append(text)

        if not uncached_texts:
            return results

        # Batch embed
        model = self._get_model()
        embeddings = model.encode(
            uncached_texts,
            convert_to_numpy=True,
            batch_size=self.config.batch_size,
        ).tolist()

        for j, embedding in enumerate(embeddings):
            idx = uncached_indices[j]
            results[idx] = embedding
            self._set_cached(texts[idx], embedding)

        self.logger.info(
            "huggingface_batch_embedding_generated",
            count=len(uncached_texts),
            model=self.config.model_name,
        )
        return results


class CohereEmbedding(BaseEmbeddingModel):
    """Cohere embedding model."""

    def __init__(self, config: EmbeddingConfig = None):
        super().__init__(config)
        if not config:
            self.config.model_name = "embed-english-v3.0"
            self.config.dimension = 1024
        self._client = None

    def _get_client(self):
        """Lazy-load Cohere client."""
        if self._client is None:
            try:
                import cohere
            except ImportError:
                raise ImportError(
                    "cohere package not installed. Install with: pip install cohere"
                )

            self._client = cohere.AsyncClient(api_key=self.config.api_key)
        return self._client

    @property
    def dimension(self) -> int:
        return self.config.dimension

    async def embed(self, text: str) -> List[float]:
        """Generate embedding using Cohere."""
        cached = self._get_cached(text)
        if cached:
            return cached

        client = self._get_client()
        response = await client.embed(
            texts=[text],
            model=self.config.model_name,
            input_type="search_document",
        )

        embedding = response.embeddings[0]
        self._set_cached(text, embedding)

        self.logger.debug("cohere_embedding_generated", model=self.config.model_name)
        return embedding

    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for multiple texts."""
        # Check cache
        results = [None] * len(texts)
        uncached_indices = []
        uncached_texts = []

        for i, text in enumerate(texts):
            cached = self._get_cached(text)
            if cached:
                results[i] = cached
            else:
                uncached_indices.append(i)
                uncached_texts.append(text)

        if not uncached_texts:
            return results

        client = self._get_client()

        # Process in batches (Cohere limit is 96)
        batch_size = min(self.config.batch_size, 96)

        for batch_start in range(0, len(uncached_texts), batch_size):
            batch_end = min(batch_start + batch_size, len(uncached_texts))
            batch = uncached_texts[batch_start:batch_end]

            response = await client.embed(
                texts=batch,
                model=self.config.model_name,
                input_type="search_document",
            )

            for j, embedding in enumerate(response.embeddings):
                idx = uncached_indices[batch_start + j]
                results[idx] = embedding
                self._set_cached(texts[idx], embedding)

        self.logger.info(
            "cohere_batch_embedding_generated",
            count=len(uncached_texts),
            model=self.config.model_name,
        )
        return results


class MockEmbedding(BaseEmbeddingModel):
    """Mock embedding model for testing."""

    def __init__(self, config: EmbeddingConfig = None):
        super().__init__(config)
        if not config:
            self.config.dimension = 384

    @property
    def dimension(self) -> int:
        return self.config.dimension

    async def embed(self, text: str) -> List[float]:
        """Generate deterministic mock embedding based on text hash."""
        cached = self._get_cached(text)
        if cached:
            return cached

        # Generate deterministic embedding from text hash
        import hashlib
        hash_bytes = hashlib.sha256(text.encode()).digest()

        # Convert to floats between -1 and 1
        embedding = []
        for i in range(self.config.dimension):
            byte_idx = i % len(hash_bytes)
            value = (hash_bytes[byte_idx] / 255.0) * 2 - 1
            embedding.append(value)

        self._set_cached(text, embedding)
        return embedding

    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """Generate mock embeddings for multiple texts."""
        return [await self.embed(text) for text in texts]


# Type alias for embedding provider
EmbeddingProvider = Union[
    OpenAIEmbedding,
    HuggingFaceEmbedding,
    CohereEmbedding,
    MockEmbedding,
]


def create_embedding_model(
    provider: str = "openai",
    config: EmbeddingConfig = None,
) -> BaseEmbeddingModel:
    """
    Factory function to create embedding models.

    Args:
        provider: Embedding provider (openai, huggingface, cohere, mock)
        config: Model configuration

    Returns:
        Configured embedding model instance

    Examples:
        >>> # OpenAI embeddings
        >>> model = create_embedding_model("openai")
        >>> embedding = await model.embed("Hello world")

        >>> # HuggingFace embeddings (local, free)
        >>> model = create_embedding_model("huggingface", EmbeddingConfig(
        ...     model_name="all-MiniLM-L6-v2",
        ...     dimension=384,
        ... ))

        >>> # Mock for testing
        >>> model = create_embedding_model("mock")
    """
    provider = provider.lower()
    config = config or EmbeddingConfig()

    if provider == "openai":
        return OpenAIEmbedding(config)
    elif provider in ("huggingface", "sentence-transformers", "local"):
        return HuggingFaceEmbedding(config)
    elif provider == "cohere":
        return CohereEmbedding(config)
    elif provider in ("mock", "test"):
        return MockEmbedding(config)
    else:
        raise ValueError(f"Unknown embedding provider: {provider}")
