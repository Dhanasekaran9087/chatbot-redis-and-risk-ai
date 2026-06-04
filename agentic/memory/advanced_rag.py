"""
Advanced RAG (Retrieval-Augmented Generation) Module.
 
Implements 8 key improvements for better retrieval and answer quality:
 
1. Query Rewriting - Generate multiple search queries from user question
2. HyDE (Hypothetical Document Embedding) - Search using hypothetical answers
3. Hybrid Search - Combine semantic (embedding) + keyword (BM25) search
4. Cross-Encoder Re-ranking - Re-rank results for better precision
5. Parent-Child Chunking - Small chunks for search, large for context
6. Query Expansion - Add synonyms and related terms
7. Synthesis Agent - Combine information from multiple chunks
8. Configurable thresholds - Lower min_score, higher top_k
 
Usage:
    from agentic.memory.advanced_rag import AdvancedRAGPipeline, AdvancedRAGConfig
 
    config = AdvancedRAGConfig(
        enable_query_rewriting=True,
        enable_hyde=True,
        enable_hybrid_search=True,
        enable_reranking=True,
    )
 
    rag = AdvancedRAGPipeline(config)
    await rag.initialize()
    await rag.ingest_file("document.pdf")
    response = await rag.query("What are the approved methods?")
"""
 
import asyncio
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple
from uuid import uuid4
 
from pydantic import BaseModel, Field
 
from agentic.memory.chunker import (
    BaseChunker,
    Chunk,
    ChunkerConfig,
    create_chunker,
)
from agentic.memory.embeddings import (
    BaseEmbeddingModel,
    EmbeddingConfig,
    create_embedding_model,
)
from agentic.memory.vector_store import (
    BaseVectorStore,
    VectorSearchResult,
    VectorStoreConfig,
    create_vector_store,
)
from agentic.memory.rag import RAGConfig, RAGResponse, RetrievedContext
from agentic.observability.logger import AgenticLogger
 
 
# =============================================================================
# Configuration
# =============================================================================
 
class AdvancedRAGConfig(BaseModel):
    """Configuration for Advanced RAG pipeline."""
 
    # Base RAG settings
    chunk_size: int = Field(default=256)  # Smaller for better matching
    chunk_overlap: int = Field(default=64)
    chunking_strategy: str = Field(default="recursive")
 
    # Embedding settings
    embedding_provider: str = Field(default="openai")
    embedding_model: str = Field(default="text-embedding-3-small")
 
    # Vector store settings
    vector_store_type: str = Field(default="chroma")
    collection_name: str = Field(default="advanced_rag")
 
    # Retrieval settings - more permissive defaults
    top_k: int = Field(default=15)  # Retrieve more chunks
    min_relevance_score: float = Field(default=0.0)  # RRF scores are ~0.01, so disable by default
    max_context_length: int = Field(default=8000)
 
    # === ADVANCED FEATURES ===
 
    # 1. Query Rewriting
    enable_query_rewriting: bool = Field(default=True)
    num_query_rewrites: int = Field(default=3)
 
    # 2. HyDE (Hypothetical Document Embedding)
    enable_hyde: bool = Field(default=True)
 
    # 3. Hybrid Search (Semantic + BM25)
    enable_hybrid_search: bool = Field(default=True)
    bm25_weight: float = Field(default=0.3)  # Weight for BM25 vs semantic
    semantic_weight: float = Field(default=0.7)
 
    # 4. Cross-Encoder Re-ranking
    enable_reranking: bool = Field(default=True)
    rerank_model: str = Field(default="cross-encoder/ms-marco-MiniLM-L-6-v2")
    rerank_top_k: int = Field(default=5)  # Final top-k after reranking
 
    # 5. Parent-Child Chunking
    enable_parent_child: bool = Field(default=True)
    parent_chunk_size: int = Field(default=1024)
    child_chunk_size: int = Field(default=256)
 
    # 6. Query Expansion
    enable_query_expansion: bool = Field(default=True)
 
    # 7. Synthesis Agent
    enable_synthesis: bool = Field(default=True)
 
    # LLM settings (for query rewriting, HyDE, synthesis)
    llm_model: str = Field(default="gpt-4o-mini")
 
 
# =============================================================================
# BM25 Index for Keyword Search
# =============================================================================
 
class BM25Index:
    """Simple BM25 index for keyword-based search."""
 
    def __init__(self):
        self._documents: List[str] = []
        self._doc_ids: List[str] = []
        self._metadatas: List[Dict] = []
        self._bm25 = None
        self._tokenized_docs: List[List[str]] = []
 
    def _tokenize(self, text: str) -> List[str]:
        """Simple tokenization."""
        # Lowercase and split on non-alphanumeric
        tokens = re.findall(r'\b\w+\b', text.lower())
        return tokens
 
    def add_documents(
        self,
        documents: List[str],
        ids: List[str],
        metadatas: Optional[List[Dict]] = None,
    ) -> None:
        """Add documents to the BM25 index."""
        self._documents.extend(documents)
        self._doc_ids.extend(ids)
        self._metadatas.extend(metadatas or [{} for _ in documents])
 
        # Tokenize and rebuild index
        new_tokenized = [self._tokenize(doc) for doc in documents]
        self._tokenized_docs.extend(new_tokenized)
 
        # Try to use rank_bm25 if available, otherwise use simple TF-IDF
        try:
            from rank_bm25 import BM25Okapi
            self._bm25 = BM25Okapi(self._tokenized_docs)
        except ImportError:
            # Fallback: simple term frequency matching
            self._bm25 = None
 
    def search(self, query: str, top_k: int = 10) -> List[Tuple[str, float, Dict]]:
        """Search the BM25 index."""
        if not self._documents:
            return []
 
        query_tokens = self._tokenize(query)
 
        if self._bm25 is not None:
            # Use BM25
            scores = self._bm25.get_scores(query_tokens)
        else:
            # Fallback: simple term frequency
            scores = []
            for doc_tokens in self._tokenized_docs:
                score = sum(1 for t in query_tokens if t in doc_tokens)
                scores.append(score)
 
        # Get top-k results
        indexed_scores = list(enumerate(scores))
        indexed_scores.sort(key=lambda x: x[1], reverse=True)
 
        results = []
        for idx, score in indexed_scores[:top_k]:
            if score > 0:
                results.append((
                    self._doc_ids[idx],
                    float(score),
                    self._metadatas[idx],
                ))
 
        return results
 
 
# =============================================================================
# Query Expansion
# =============================================================================
 
# Domain-specific synonyms (can be extended)
SYNONYM_MAP = {
    # Technical terms
    "grounding": ["earthing", "ground connection", "grounded", "earth"],
    "approved": ["acceptable", "compliant", "authorized", "permitted", "allowed"],
    "method": ["technique", "procedure", "approach", "process"],
    "inspection": ["examination", "check", "review", "assessment", "audit"],
    "equipment": ["apparatus", "device", "machinery", "gear"],
    "electrical": ["electric", "power", "voltage"],
    "safety": ["protection", "safeguard", "security"],
    "requirement": ["specification", "standard", "regulation", "rule"],
    "system": ["setup", "configuration", "arrangement"],
    "test": ["examination", "verification", "check"],
}
 
 
def expand_query(query: str) -> List[str]:
    """Expand query with synonyms."""
    expanded_queries = [query]
    query_lower = query.lower()
 
    for term, synonyms in SYNONYM_MAP.items():
        if term in query_lower:
            for synonym in synonyms[:2]:  # Limit to 2 synonyms per term
                print("synonyms",synonyms[:2])
                expanded = query_lower.replace(term, synonym)
                if expanded != query_lower:
                    expanded_queries.append(expanded)
 
    return list(set(expanded_queries))[:5]  # Max 5 variations
 
 
# =============================================================================
# Parent-Child Chunk Manager
# =============================================================================
 
@dataclass
class ParentChildChunk:
    """A chunk with parent-child relationship."""
    child_id: str
    child_content: str
    parent_id: str
    parent_content: str
    metadata: Dict[str, Any] = field(default_factory=dict)
 
 
class ParentChildChunker:
    """Manages parent-child chunk relationships."""
 
    def __init__(self, parent_size: int = 1024, child_size: int = 256, overlap: int = 50):
        self.parent_chunker = create_chunker(
            "recursive",
            ChunkerConfig(chunk_size=parent_size, chunk_overlap=overlap)
        )
        self.child_chunker = create_chunker(
            "recursive",
            ChunkerConfig(chunk_size=child_size, chunk_overlap=overlap // 2)
        )
        self._parent_map: Dict[str, str] = {}  # child_id -> parent_content
 
    def chunk(self, text: str, metadata: Optional[Dict] = None) -> List[ParentChildChunk]:
        """Create parent-child chunks."""
        metadata = metadata or {}
        results = []
 
        # First, create parent chunks
        parent_chunks = self.parent_chunker.chunk(text, metadata)
 
        for parent in parent_chunks:
            # Create child chunks from each parent
            child_chunks = self.child_chunker.chunk(parent.content, metadata)
 
            for child in child_chunks:
                pc_chunk = ParentChildChunk(
                    child_id=child.id,
                    child_content=child.content,
                    parent_id=parent.id,
                    parent_content=parent.content,
                    metadata={**metadata, "parent_id": parent.id},
                )
                results.append(pc_chunk)
                self._parent_map[child.id] = parent.content
 
        return results
 
    def get_parent(self, child_id: str) -> Optional[str]:
        """Get parent content for a child chunk."""
        return self._parent_map.get(child_id)
 
 
# =============================================================================
# Advanced RAG Pipeline
# =============================================================================
 
class AdvancedRAGPipeline:
    """
    Advanced RAG Pipeline with 8 key improvements.
 
    Features:
    1. Query Rewriting - Multiple search queries
    2. HyDE - Hypothetical document embedding
    3. Hybrid Search - Semantic + BM25
    4. Re-ranking - Cross-encoder precision
    5. Parent-Child Chunking - Better context
    6. Query Expansion - Synonym matching
    7. Synthesis Agent - Multi-chunk reasoning
    8. Optimized thresholds - More permissive retrieval
    """
 
    def __init__(
        self,
        config: AdvancedRAGConfig = None,
        llm_client: Any = None,  # OpenAI client or similar
    ):
        self.config = config or AdvancedRAGConfig()
        self.logger = AgenticLogger(__name__)
 
        # Components
        self._embedding_model: Optional[BaseEmbeddingModel] = None
        self._vector_store: Optional[BaseVectorStore] = None
        self._bm25_index: Optional[BM25Index] = None
        self._parent_child_chunker: Optional[ParentChildChunker] = None
        self._reranker = None
        self._llm_client = llm_client
        
 
        self._initialized = False
 
    async def initialize(self) -> None:
        """Initialize all components."""
        if self._initialized:
            return
 
        # Initialize embedding model
        self._embedding_model = create_embedding_model(
            provider=self.config.embedding_provider,
            config=EmbeddingConfig(model_name=self.config.embedding_model),
        )
 
        # Initialize vector store
        self._vector_store = create_vector_store(
            store_type=self.config.vector_store_type,
            config=VectorStoreConfig(
                collection_name=self.config.collection_name,
                dimension=self._embedding_model.dimension,
            ),
        )
        await self._vector_store.initialize()
 
        # Initialize BM25 index for hybrid search
        if self.config.enable_hybrid_search:
            self._bm25_index = BM25Index()
 
        # Initialize parent-child chunker
        if self.config.enable_parent_child:
            self._parent_child_chunker = ParentChildChunker(
                parent_size=self.config.parent_chunk_size,
                child_size=self.config.child_chunk_size,
            )
 
        # Initialize cross-encoder for reranking
        if self.config.enable_reranking:
            try:
                from sentence_transformers import CrossEncoder
                self._reranker = CrossEncoder(self.config.rerank_model)
                self.logger.info("cross_encoder_loaded", model=self.config.rerank_model)
            except ImportError:
                self.logger.warning("sentence_transformers_not_installed")
                self._reranker = None
 
        # Initialize LLM client if not provided
        if self._llm_client is None:
            try:
                from openai import AsyncOpenAI
                self._llm_client = AsyncOpenAI()
            except ImportError:
                self.logger.warning("openai_not_installed")
 
        self._initialized = True
        self.logger.info("advanced_rag_initialized", config=self.config.model_dump())
 
    async def ingest_text(
        self,
        text: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> List[str]:
        """Ingest text into the pipeline."""
        if not self._initialized:
            await self.initialize()
        print("1223",metadata)
        metadata = metadata or {}
        metadata["ingested_at"] = datetime.utcnow().isoformat()
        chunk_ids = []
 
        if self.config.enable_parent_child and self._parent_child_chunker:
            # Use parent-child chunking
            pc_chunks = self._parent_child_chunker.chunk(text, metadata)
 
            for pc in pc_chunks:
                # Store child embedding (for search)
                embedding = await self._embedding_model.embed(pc.child_content)
 
                await self._vector_store.add(
                    ids=[pc.child_id],
                    embeddings=[embedding],
                    metadatas=[{
                        **pc.metadata,
                        "content": pc.child_content,
                        "parent_content": pc.parent_content,
                    }],
                )
                chunk_ids.append(pc.child_id)
 
                # Add to BM25 index
                if self._bm25_index:
                    self._bm25_index.add_documents(
                        [pc.child_content],
                        [pc.child_id],
                        [pc.metadata],
                    )
        else:
            # Standard chunking
            chunker = create_chunker(
                self.config.chunking_strategy,
                ChunkerConfig(
                    chunk_size=self.config.chunk_size,
                    chunk_overlap=self.config.chunk_overlap,
                ),
            )
            chunks = chunker.chunk(text, metadata)
 
            for chunk in chunks:
                embedding = await self._embedding_model.embed(chunk.content)
 
                await self._vector_store.add(
                    ids=[chunk.id],
                    embeddings=[embedding],
                    metadatas=[{**chunk.metadata, "content": chunk.content}],
                )
                chunk_ids.append(chunk.id)
 
                # Add to BM25 index
                if self._bm25_index:
                    self._bm25_index.add_documents(
                        [chunk.content],
                        [chunk.id],
                        [chunk.metadata],
                    )
 
        self.logger.info("text_ingested", num_chunks=len(chunk_ids))
        return chunk_ids
 
    async def ingest_file(
        self,
        file_path: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> List[str]:
        """Ingest a file into the pipeline."""
        import os
 
        if not os.path.exists(file_path):
            raise FileNotFoundError(f"File not found: {file_path}")
 
        with open(file_path, "r", encoding="utf-8") as f:
            text = f.read()
 
        file_metadata = metadata or {}
        file_metadata.update({
            "source": file_path,
            "filename": os.path.basename(file_path),
        })
 
        return await self.ingest_text(text, file_metadata)
 
    # =========================================================================
    # Query Enhancement Methods
    # =========================================================================
 
    async def _rewrite_query(self, query: str) -> List[str]:
        """Generate multiple search queries using LLM."""
        if not self._llm_client or not self.config.enable_query_rewriting:
            return [query]
 
        try:
            prompt = f"""Generate {self.config.num_query_rewrites} alternative search queries for the following question.
Each query should approach the topic from a different angle or use different terminology.
Return ONLY the queries, one per line, no numbering or explanation.
 
Original question: {query}
 
Alternative queries:"""
 
            response = await self._llm_client.chat.completions.create(
                model=self.config.llm_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.7,
                max_tokens=200,
            )
 
            rewritten = response.choices[0].message.content.strip().split("\n")
            rewritten = [q.strip() for q in rewritten if q.strip()]
 
            # Include original query
            all_queries = [query] + rewritten[:self.config.num_query_rewrites]
            self.logger.debug("query_rewritten", original=query, rewritten=all_queries)
            return all_queries
 
        except Exception as e:
            self.logger.warning("query_rewrite_failed", error=str(e))
            return [query]
 
    async def _generate_hyde(self, query: str) -> str:
        """Generate hypothetical document using HyDE."""
        if not self._llm_client or not self.config.enable_hyde:
            return query
 
        try:
            prompt = f"""Write a detailed paragraph that would answer the following question.
Write as if you are quoting from an official document or manual.
Be specific and technical.
 
Question: {query}
 
Answer paragraph:"""
 
            response = await self._llm_client.chat.completions.create(
                model=self.config.llm_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.3,
                max_tokens=300,
            )
 
            hyde_doc = response.choices[0].message.content.strip()
            self.logger.debug("hyde_generated", query=query, hyde_length=len(hyde_doc))
            return hyde_doc
 
        except Exception as e:
            self.logger.warning("hyde_generation_failed", error=str(e))
            return query
 
    def _expand_query(self, query: str) -> List[str]:
        """Expand query with synonyms."""
        if not self.config.enable_query_expansion:
            return [query]
        return expand_query(query)
 
    # =========================================================================
    # Search Methods
    # =========================================================================
 
    async def _semantic_search(
        self,
        query: str,
        where: Dict[str, Any],
        top_k: int,
    ) -> List[VectorSearchResult]:
        """Perform semantic search using embeddings."""
        embedding = await self._embedding_model.embed(query)
        where = where or {}
        where = {k: v for k, v in where.items() if v is not None}
        results = await self._vector_store.search(
            query_embedding=embedding,
            where=where,
            limit=top_k,
        )
        return results
 
    def _bm25_search(
        self,
        query: str,
        top_k: int,
    ) -> List[Tuple[str, float, Dict]]:
        """Perform BM25 keyword search."""
        if not self._bm25_index:
            return []
        return self._bm25_index.search(query, top_k)
 
    async def _hybrid_search(
        self,
        query: str,
        where: Dict[str, Any],
        top_k: int,
    ) -> List[VectorSearchResult]:
        """Combine semantic and BM25 search using Reciprocal Rank Fusion."""
        # Get semantic results
        where = where or {}
        where = {k: v for k, v in where.items() if v is not None}
        semantic_results = await self._semantic_search(query, where, top_k * 2)
        
        # Get BM25 results
        bm25_results = self._bm25_search(query, top_k * 2)
 
        filtered_bm25 = []
        for doc_id, score, meta in bm25_results:
           if all(meta.get(k) == v for k, v in where.items()):
              filtered_bm25.append((doc_id, score, meta))
        # Reciprocal Rank Fusion
        k = 60  # RRF constant
        scores: Dict[str, float] = {}
        metadata_map: Dict[str, Dict] = {}
 
        # Add semantic scores
        for rank, result in enumerate(semantic_results):
            rrf_score = self.config.semantic_weight / (k + rank + 1)
            scores[result.id] = scores.get(result.id, 0) + rrf_score
            metadata_map[result.id] = result.metadata
 
        # Add BM25 scores
        for rank, (doc_id, _, meta) in enumerate(filtered_bm25):
            rrf = self.config.bm25_weight / (k + rank + 1)
            scores[doc_id] = scores.get(doc_id, 0) + rrf
            metadata_map.setdefault(doc_id, meta)
 
        # Sort by combined score
        sorted_ids = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)
 
        # Create results
        results = []
        for doc_id in sorted_ids[:top_k]:
            results.append(VectorSearchResult(
                id=doc_id,
                score=scores[doc_id],
                metadata=metadata_map.get(doc_id, {}),
            ))
 
        return results
 
    def _rerank_results(
        self,
        query: str,
        results: List[VectorSearchResult],
        top_k: int,
    ) -> List[VectorSearchResult]:
        """Re-rank results using cross-encoder."""
        if not self._reranker or not results:
            return results[:top_k]
 
        try:
            # Prepare pairs for cross-encoder
            pairs = [
                (query, r.metadata.get("content", ""))
                for r in results
            ]
 
            # Get cross-encoder scores
            ce_scores = self._reranker.predict(pairs)
 
            # Combine with original scores
            scored_results = []
            for result, ce_score in zip(results, ce_scores):
                # Weighted combination
                combined_score = 0.3 * result.score + 0.7 * float(ce_score)
                scored_results.append((result, combined_score))
 
            # Sort by combined score
            scored_results.sort(key=lambda x: x[1], reverse=True)
 
            # Update scores and return top-k
            reranked = []
            for result, score in scored_results[:top_k]:
                reranked.append(VectorSearchResult(
                    id=result.id,
                    score=score,
                    metadata=result.metadata,
                ))
 
            self.logger.debug("results_reranked", original=len(results), final=len(reranked))
            return reranked
 
        except Exception as e:
            self.logger.warning("reranking_failed", error=str(e))
            return results[:top_k]
 
    # =========================================================================
    # Main Retrieval
    # =========================================================================
 
    async def retrieve(
        self,
        query: str,
        where: Dict[str, Any],
        top_k: Optional[int] = None,
    ) -> RetrievedContext:
        """
        Retrieve relevant context using all enabled enhancements.
 
        Flow:
        1. Query Expansion → Multiple query variants
        2. Query Rewriting → LLM-generated alternatives
        3. HyDE → Hypothetical document for search
        4. Hybrid Search → Semantic + BM25
        5. Re-ranking → Cross-encoder precision
        6. Return parent content if parent-child enabled
        """
        if not self._initialized:
            await self.initialize()
 
        top_k = top_k or self.config.top_k
        all_results: Dict[str, VectorSearchResult] = {}
 
        # 1. Query Expansion
        expanded_queries = self._expand_query(query)
 
        # 2. Query Rewriting
        rewritten_queries = await self._rewrite_query(query)
 
        # Combine all query variants
        all_queries = list(set(expanded_queries + rewritten_queries))
        self.logger.debug("query_variants", count=len(all_queries), queries=all_queries)
 
        # 3. HyDE - Generate hypothetical document
        hyde_query = await self._generate_hyde(query)
        if hyde_query != query:
            all_queries.append(hyde_query)
 
        # 4. Search with all query variants
        for q in all_queries:
            if self.config.enable_hybrid_search:
                results = await self._hybrid_search(q, where, top_k)
            else:
                results = await self._semantic_search(q, where, top_k)
 
            # Deduplicate by ID, keeping highest score
            for r in results:
                if r.id not in all_results or r.score > all_results[r.id].score:
                    all_results[r.id] = r
 
        # Sort all results by score
        sorted_results = sorted(
            all_results.values(),
            key=lambda x: x.score,
            reverse=True
        )[:top_k * 2]  # Get more for reranking
 
        # 5. Re-ranking
        if self.config.enable_reranking:
            final_results = self._rerank_results(
                query,
                sorted_results,
                self.config.rerank_top_k,
            )
        else:
            final_results = sorted_results[:top_k]
 
        # 6. Build context (use parent content if available)
        chunks = []
        scores = []
 
        for result in final_results:
            if result.score < self.config.min_relevance_score:
                continue
 
            # Get content (prefer parent if available)
            content = result.metadata.get("parent_content") or result.metadata.get("content", "")
 
            chunk = Chunk(
                id=result.id,
                content=content,
                metadata=result.metadata,
                chunk_index=0,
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
            num_queries=len(all_queries),
            total_results=len(all_results),
            final_chunks=len(limited_chunks),
        )
 
        return RetrievedContext(
            chunks=limited_chunks,
            scores=limited_scores,
            total_tokens=total_length // 4,
        )
 
    # =========================================================================
    # Synthesis Agent
    # =========================================================================
 
    async def _synthesize_answer(
        self,
        query: str,
        context: RetrievedContext,
    ) -> str:
        """Use LLM to synthesize answer from multiple chunks."""
        if not self._llm_client:
            return context.to_text()
 
        # Format context with source info
        context_parts = []
        for i, (chunk, score) in enumerate(zip(context.chunks, context.scores), 1):
            source = chunk.metadata.get("source", "unknown")
            context_parts.append(
                f"[Source {i}: {source}, Relevance: {score:.2f}]\n{chunk.content}"
            )
        context_text = "\n\n---\n\n".join(context_parts)
 
        prompt = f"""You are an expert assistant analyzing documents to answer questions.
 
TASK: Answer the question using ONLY the provided context. If the information is spread across multiple sources, synthesize a coherent answer.
 
RULES:
1. Only use information from the provided context
2. If the context doesn't contain enough information, say so clearly
3. Cite sources when possible (e.g., "According to Source 1...")
4. Be specific and detailed
5. If information conflicts between sources, note the discrepancy
 
CONTEXT:
{context_text}
 
QUESTION: {query}
 
ANSWER:"""
 
        try:
            response = await self._llm_client.chat.completions.create(
                model=self.config.llm_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
                max_tokens=1000,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            self.logger.error("synthesis_failed", error=str(e))
            return context.to_text()
 
    # =========================================================================
    # Main Query Method
    # =========================================================================
 
    async def query(
        self,
        query: str,
        where: Optional[Dict[str, Any]] = None,
        llm_callback: Optional[Callable] = None,
        top_k: Optional[int] = None,
    ) -> RAGResponse:
        """
        Query the Advanced RAG pipeline.
 
        Args:
            query: User's question
            llm_callback: Optional custom LLM callback
            top_k: Number of chunks to retrieve
 
        Returns:
            RAGResponse with answer and sources
        """
        print("where in advanced rag ret",where)
        print("top_k",top_k)
        print("llm_client in advanced rag ret34534534",self._llm_client)
        # Retrieve context with all enhancements
        context = await self.retrieve(query=query, where=where, top_k=top_k)
        print("context in advanced rag ret",context)
        print("query in advanced rag ret",query)
        if not context.chunks:
            return RAGResponse(
                answer="I couldn't find any relevant information in the documents to answer your question. "
                       "Try rephrasing your question or asking about a different topic.",
                context=context,
                query=query,
                metadata={"no_context": True, "enhancements_used": self._get_enabled_features()},
            )
        # Generate answer
        if llm_callback:
            # Use custom callback
            answer = await llm_callback(context.to_text(), query)
        elif self.config.enable_synthesis and self._llm_client:
            # Use synthesis agent
            answer = await self._synthesize_answer(query, context)
        else:
            # Return formatted context
            answer = context.to_numbered_text()
 
        return RAGResponse(
            answer=answer,
            context=context,
            query=query,
            metadata={
                "num_chunks": len(context.chunks),
                "top_score": context.scores[0] if context.scores else 0,
                "enhancements_used": self._get_enabled_features(),
            },
        )
 
    def _get_enabled_features(self) -> List[str]:
        """Get list of enabled features."""
        features = []
        if self.config.enable_query_rewriting:
            features.append("query_rewriting")
        if self.config.enable_hyde:
            features.append("hyde")
        if self.config.enable_hybrid_search:
            features.append("hybrid_search")
        if self.config.enable_reranking:
            features.append("reranking")
        if self.config.enable_parent_child:
            features.append("parent_child_chunking")
        if self.config.enable_query_expansion:
            features.append("query_expansion")
        if self.config.enable_synthesis:
            features.append("synthesis_agent")
        return features
 
    async def get_stats(self) -> Dict[str, Any]:
        """Get pipeline statistics."""
        return {
            "initialized": self._initialized,
            "config": self.config.model_dump(),
            "enabled_features": self._get_enabled_features(),
            "embedding_dimension": self._embedding_model.dimension if self._embedding_model else None,
            "bm25_documents": len(self._bm25_index._documents) if self._bm25_index else 0,
        }
 
 
# =============================================================================
# Convenience Function
# =============================================================================
 
async def create_advanced_rag(
    enable_all: bool = True,
    **kwargs,
) -> AdvancedRAGPipeline:
    """
    Create and initialize an Advanced RAG pipeline.
 
    Args:
        enable_all: Enable all advanced features
        **kwargs: Override specific config options
 
    Returns:
        Initialized AdvancedRAGPipeline
 
    Example:
        >>> rag = await create_advanced_rag()
        >>> await rag.ingest_file("document.pdf")
        >>> response = await rag.query("What are the requirements?")
    """
    config_dict = {
        "enable_query_rewriting": enable_all,
        "enable_hyde": enable_all,
        "enable_hybrid_search": enable_all,
        "enable_reranking": enable_all,
        "enable_parent_child": enable_all,
        "enable_query_expansion": enable_all,
        "enable_synthesis": enable_all,
    }
    config_dict.update(kwargs)
 
    config = AdvancedRAGConfig(**config_dict)
    pipeline = AdvancedRAGPipeline(config)
    await pipeline.initialize()
 
    return pipeline