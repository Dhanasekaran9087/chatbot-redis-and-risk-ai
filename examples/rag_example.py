# """
# RAG (Retrieval-Augmented Generation) Example.

# Demonstrates Document Q&A capabilities:
# 1. Simple DocumentQA usage
# 2. Full RAG pipeline with configuration
# 3. Custom embedding and vector store
# 4. Integration with agents
# """

# import asyncio
# from typing import Optional

# # RAG components
# from agentic.memory import (
#     # Simple interface
#     DocumentQA,
#     # Full pipeline
#     RAGPipeline,
#     RAGConfig,
#     RAGResponse,
#     # Embeddings
#     create_embedding_model,
#     EmbeddingConfig,
#     # Vector stores
#     create_vector_store,
#     VectorStoreConfig,
#     # Chunking
#     chunk_text,
#     create_chunker,
#     ChunkerConfig,
# )


# # =============================================================================
# # Example 1: Simple Document Q&A
# # =============================================================================

# async def simple_document_qa():
#     """
#     Simplest way to do document Q&A.
#     Uses DocumentQA class with sensible defaults.
#     """
#     print("\n" + "=" * 60)
#     print("Example 1: Simple Document Q&A")
#     print("=" * 60)

#     # Create Q&A system with mock embeddings (for demo without API keys)
#     qa = DocumentQA(
#         embedding_provider="mock",  # Use "openai" in production
#         vector_store_type="chroma",
#     )

#     # Add some documents
#     sample_text = """
#     The Agentic AI Framework is a production-ready platform for building
#     multi-agent AI systems. It provides:

#     - Agent lifecycle management with spawning and termination
#     - A2A (Agent-to-Agent) communication protocol
#     - Multiple memory systems: episodic, semantic, working, and shared
#     - RAG pipeline for document Q&A
#     - Tool integration with sandboxing
#     - Workflow orchestration patterns

#     The framework is built on LangGraph for state management and supports
#     OpenTelemetry for observability. It's designed for enterprise use with
#     features like RBAC, encryption, and audit logging.
#     """

#     num_chunks = await qa.add_text(sample_text, source="framework_overview")
#     print(f"Added document with {num_chunks} chunks")

#     # Ask questions (without LLM - returns context)
#     answer = await qa.ask("What memory systems does the framework support?")
#     print(f"\nQuestion: What memory systems does the framework support?")
#     print(f"Answer:\n{answer[:500]}...")

#     # Get full response with sources
#     response = await qa.ask_with_sources("What is the A2A protocol?")
#     print(f"\nQuestion: What is the A2A protocol?")
#     print(f"Sources: {response.sources}")
#     print(f"Number of chunks used: {len(response.context.chunks)}")


# # =============================================================================
# # Example 2: Full RAG Pipeline with Configuration
# # =============================================================================

# async def configured_rag_pipeline():
#     """
#     Full RAG pipeline with custom configuration.
#     """
#     print("\n" + "=" * 60)
#     print("Example 2: Configured RAG Pipeline")
#     print("=" * 60)

#     # Configure the pipeline
#     config = RAGConfig(
#         # Chunking settings
#         chunk_size=256,
#         chunk_overlap=30,
#         chunking_strategy="recursive",

#         # Embedding settings (use mock for demo)
#         embedding_provider="mock",
#         embedding_model="mock-model",

#         # Vector store
#         vector_store_type="chroma",
#         collection_name="demo_docs",

#         # Retrieval settings
#         top_k=3,
#         min_relevance_score=0.3,

#         # Response settings
#         max_context_length=2000,
#     )

#     # Create and initialize pipeline
#     rag = RAGPipeline(config)
#     await rag.initialize()

#     # Ingest multiple documents
#     docs = [
#         {
#             "content": """
#             Python is a high-level, interpreted programming language known for
#             its clear syntax and readability. It supports multiple paradigms
#             including procedural, object-oriented, and functional programming.
#             Python has a large standard library and active community.
#             """,
#             "source": "python_intro.txt",
#             "category": "programming",
#         },
#         {
#             "content": """
#             Machine learning is a subset of artificial intelligence that enables
#             systems to learn from data. Common approaches include supervised
#             learning, unsupervised learning, and reinforcement learning.
#             Deep learning uses neural networks with many layers.
#             """,
#             "source": "ml_basics.txt",
#             "category": "ai",
#         },
#         {
#             "content": """
#             Vector databases are specialized for storing and searching high-dimensional
#             vectors. They use algorithms like HNSW and IVF for approximate nearest
#             neighbor search. Popular options include ChromaDB, Qdrant, Pinecone,
#             and Weaviate.
#             """,
#             "source": "vector_db.txt",
#             "category": "databases",
#         },
#     ]

#     chunk_ids = await rag.ingest_documents(docs)
#     print(f"Ingested {len(docs)} documents, created {len(chunk_ids)} chunks")

#     # Query the pipeline
#     queries = [
#         "What programming paradigms does Python support?",
#         "What is deep learning?",
#         "What algorithms do vector databases use?",
#     ]

#     for query in queries:
#         response = await rag.query(query)
#         print(f"\nQ: {query}")
#         print(f"A: {response.answer[:300]}...")
#         print(f"   Top score: {response.metadata.get('top_score', 0):.2f}")

#     # Get pipeline stats
#     stats = await rag.get_stats()
#     print(f"\nPipeline stats: {stats}")


# # =============================================================================
# # Example 3: Custom Embeddings and Chunking
# # =============================================================================

# async def custom_components():
#     """
#     Using custom embedding models and chunking strategies.
#     """
#     print("\n" + "=" * 60)
#     print("Example 3: Custom Components")
#     print("=" * 60)

#     # Custom embedding model
#     embedding_model = create_embedding_model(
#         provider="mock",  # Use "huggingface" for free local embeddings
#         config=EmbeddingConfig(
#             model_name="mock-model",
#             dimension=384,
#             batch_size=50,
#             cache_embeddings=True,
#         ),
#     )

#     # Custom vector store
#     vector_store = create_vector_store(
#         store_type="chroma",
#         config=VectorStoreConfig(
#             collection_name="custom_collection",
#             dimension=384,
#         ),
#     )
#     await vector_store.initialize()

#     # Custom chunker (paragraph-based)
#     chunker = create_chunker(
#         strategy="paragraph",
#         config=ChunkerConfig(
#             chunk_size=300,
#             chunk_overlap=50,
#             min_chunk_size=50,
#         ),
#     )

#     # Create RAG pipeline with custom components
#     rag = RAGPipeline(
#         config=RAGConfig(top_k=5),
#         embedding_model=embedding_model,
#         vector_store=vector_store,
#         chunker=chunker,
#     )
#     await rag.initialize()

#     # Test chunking directly
#     sample = """
#     First paragraph about AI agents.
#     They can perform tasks autonomously.

#     Second paragraph about memory systems.
#     Episodic memory stores events.
#     Semantic memory stores facts.

#     Third paragraph about communication.
#     Agents use A2A protocol to talk.
#     """

#     chunks = chunk_text(
#         sample,
#         chunk_size=100,
#         chunk_overlap=20,
#         strategy="paragraph",
#     )
#     print(f"Created {len(chunks)} chunks from sample text")
#     for i, chunk in enumerate(chunks):
#         print(f"  Chunk {i}: {len(chunk.content)} chars - '{chunk.content[:50]}...'")

#     # Test embedding
#     embedding = await embedding_model.embed("Test text for embedding")
#     print(f"\nEmbedding dimension: {len(embedding)}")

#     # Batch embedding
#     texts = ["First text", "Second text", "Third text"]
#     embeddings = await embedding_model.embed_batch(texts)
#     print(f"Batch embedded {len(embeddings)} texts")


# # =============================================================================
# # Example 4: RAG with LLM Callback
# # =============================================================================

# async def rag_with_llm():
#     """
#     RAG pipeline with LLM integration for answer generation.
#     """
#     print("\n" + "=" * 60)
#     print("Example 4: RAG with LLM Callback")
#     print("=" * 60)

#     # Define LLM callback (mock for demo)
#     async def mock_llm(context: str, query: str) -> str:
#         """
#         Mock LLM that generates answers from context.
#         Replace with real LLM integration (OpenAI, Anthropic, etc.)
#         """
#         # In production, you would call your LLM here:
#         # from openai import AsyncOpenAI
#         # client = AsyncOpenAI()
#         # response = await client.chat.completions.create(
#         #     model="gpt-4",
#         #     messages=[
#         #         {"role": "system", "content": f"Answer based on context:\n{context}"},
#         #         {"role": "user", "content": query},
#         #     ]
#         # )
#         # return response.choices[0].message.content

#         # Mock response for demo
#         return f"Based on the retrieved context, here's what I found about '{query}': {context[:200]}..."

#     # Create RAG pipeline
#     rag = RAGPipeline(RAGConfig(
#         embedding_provider="mock",
#         chunk_size=200,
#         top_k=3,
#     ))
#     await rag.initialize()

#     # Add documents
#     await rag.ingest_text(
#         """
#         The framework supports multiple embedding providers:
#         - OpenAI: Best quality, requires API key, models like text-embedding-3-small
#         - HuggingFace: Free, runs locally, models like all-MiniLM-L6-v2
#         - Cohere: Good quality, requires API key
#         - Mock: For testing without external dependencies

#         Vector stores supported:
#         - ChromaDB: Easy setup, good for development
#         - Qdrant: High performance, good for production
#         """,
#         metadata={"source": "embedding_docs"}
#     )

#     # Query WITH LLM callback
#     response = await rag.query(
#         "What embedding providers are available?",
#         llm_callback=mock_llm,
#     )
#     print(f"Question: What embedding providers are available?")
#     print(f"Answer: {response.answer}")
#     print(f"Sources: {response.sources}")


# # =============================================================================
# # Example 5: RAG with Metadata Filtering
# # =============================================================================

# async def rag_with_filters():
#     """
#     RAG with metadata filtering for targeted retrieval.
#     """
#     print("\n" + "=" * 60)
#     print("Example 5: RAG with Metadata Filtering")
#     print("=" * 60)

#     rag = RAGPipeline(RAGConfig(
#         embedding_provider="mock",
#         top_k=5,
#     ))
#     await rag.initialize()

#     # Ingest documents with different categories
#     await rag.ingest_text(
#         "Python list comprehensions provide concise syntax for creating lists.",
#         {"category": "python", "level": "beginner"}
#     )
#     await rag.ingest_text(
#         "Python async/await enables concurrent programming without threads.",
#         {"category": "python", "level": "advanced"}
#     )
#     await rag.ingest_text(
#         "JavaScript arrow functions use => syntax for concise function expressions.",
#         {"category": "javascript", "level": "beginner"}
#     )
#     await rag.ingest_text(
#         "JavaScript Promises handle asynchronous operations with then/catch.",
#         {"category": "javascript", "level": "intermediate"}
#     )

#     print("Ingested 4 documents with category and level metadata")

#     # Query without filter
#     response = await rag.query("How do I write async code?")
#     print(f"\nWithout filter:")
#     print(f"  Found {len(response.context.chunks)} chunks")

#     # Query with category filter (if supported by vector store)
#     # Note: Filtering depends on vector store implementation
#     print("\nNote: Metadata filtering depends on vector store support")


# # =============================================================================
# # Main
# # =============================================================================

# async def main():
#     """Run all examples."""
#     print("=" * 60)
#     print("RAG (Retrieval-Augmented Generation) Examples")
#     print("=" * 60)

#     await simple_document_qa()
#     await configured_rag_pipeline()
#     await custom_components()
#     await rag_with_llm()
#     await rag_with_filters()

#     print("\n" + "=" * 60)
#     print("All examples completed!")
#     print("=" * 60)
#     print("""
# Next steps:
# 1. Replace 'mock' with 'openai' and set OPENAI_API_KEY
# 2. Or use 'huggingface' for free local embeddings
# 3. Add real LLM callback for answer generation
# 4. See docs/RAG_PIPELINE.md for more details
#     """)


# if __name__ == "__main__":
#     asyncio.run(main())






 
import os
import asyncio
import streamlit as st
from pathlib import Path
from dotenv import load_dotenv
 
load_dotenv()
 
# Fix import path
import sys
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
 
# Import all your original components
from agentic.memory import (
    RAGPipeline,
    RAGConfig,
    create_embedding_model,
    EmbeddingConfig,
    create_vector_store,
    VectorStoreConfig,
    create_chunker,
    ChunkerConfig,
)
 
# ==================== APP SETUP ====================
st.set_page_config(page_title="Agentic RAG Q&A", layout="centered")
st.title("Document Q&A")
st.markdown("Upload your documents and ask any question")
 
if "messages" not in st.session_state:
    st.session_state.messages = []
if "rag" not in st.session_state:
    st.session_state.rag = None
 
# ==================== BUILD FULL RAG PIPELINE ====================
@st.cache_resource
def get_rag_pipeline():
    with st.spinner("Building full RAG pipeline (embedding + chunker + vector store)..."):
        # Custom chunker
        chunker = create_chunker(
            strategy="recursive",
            config=ChunkerConfig(chunk_size=512, chunk_overlap=64)
        )
        # Custom embedding model
        embedding_model = create_embedding_model(
            provider="openai",
            config=EmbeddingConfig(model_name="text-embedding-3-small")
        )
 
        # Persistent vector store
        vector_store = create_vector_store(
            store_type="chroma",
            config=VectorStoreConfig(
                collection_name="first_aid_docs",
                persist_directory="./chroma_db",
            )
        )
        asyncio.run(vector_store.initialize())
 
       
 
        # RAG config
        config = RAGConfig(top_k=6, min_relevance_score=0.2)
 
        # Full pipeline with ALL custom components
        pipeline = RAGPipeline(
            config=config,
            chunker=chunker,
            embedding_model=embedding_model,
            vector_store=vector_store,
           
        )
        asyncio.run(pipeline.initialize())
        return pipeline
 
rag = get_rag_pipeline()
 
# ==================== UPLOAD DOCUMENTS ====================
with st.sidebar:
    st.header("Upload Documents")
    files = st.file_uploader("PDF, TXT, DOCX", type=["pdf", "txt", "docx"], accept_multiple_files=True)
 
    if files:
        for file in files:
            with st.spinner(f"Loading {file.name}..."):
                try:
                    if file.name.lower().endswith(".pdf"):
                        from PyPDF2 import PdfReader
                        text = "\n".join(p.extract_text() or "" for p in PdfReader(file).pages)
                    elif file.name.lower().endswith(".txt"):
                        text = file.read().decode("utf-8")
                    elif file.name.lower().endswith(".docx"):
                        from docx import Document
                        text = "\n".join(p.text for p in Document(file).paragraphs)
 
                    if text.strip():
                        asyncio.run(rag.ingest_text(text, metadata={"source": file.name}))
                        st.success(f"Success: {file.name}")
                    else:
                        st.warning(f"Empty file: {file.name}")
                except Exception as e:
                    st.error(f"Failed {file.name}: {e}")
 
# ==================== CHAT ====================
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
 
if prompt := st.chat_input("Ask about query"):
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)
 
    with st.chat_message("assistant"):
        with st.spinner("Searching your documents..."):
            try:
                async def llm_answer(context: str, question: str) -> str:
                    from openai import AsyncOpenAI
                    client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
                    resp = await client.chat.completions.create(
                        model="gpt-4.1-mini",
                        temperature=0.1,
                        messages=[
                            {"role": "system", "content": "Answer using ONLY the provided context. If you don't know, say so.\n\nContext:\n" + context},
                            {"role": "user", "content": question}
                        ]
                    )
                    return resp.choices[0].message.content.strip()
 
                result = asyncio.run(rag.query(prompt, llm_callback=llm_answer))
 
                st.markdown(result.answer)
 
                # FIXED: Safe source display – no more format error
                if hasattr(result, "sources") and result.sources:
                    with st.expander(f"Sources used ({len(result.sources)})"):
                        for i, src in enumerate(result.sources[:6], 1):
                            # Handle both dict and object types safely
                            if isinstance(src, dict):
                                name = src.get("source", "Unknown")
                                score = src.get("score")
                                text_snippet = src.get("content", "")[:400]
                            else:
                                name = getattr(src, "source", str(src)[:60])
                                score = getattr(src, "score", None)
                                text_snippet = getattr(src, "content", str(src)[:400])
 
                            score_display = f"{score:.3f}" if isinstance(score, (int, float)) else "N/A"
                            st.caption(f"{i}. {name}  →  Score: {score_display}")
                            st.text(text_snippet + ("..." if len(text_snippet) >= 400 else ""))
 
                st.session_state.messages.append({"role": "assistant", "content": result.answer})
 
            except Exception as e:
                st.error(f"Error: {e}")
                st.info("Check: OPENAI_API_KEY in .env + document uploaded")
 
# ==================== FOOTER ====================
st.sidebar.success("Full Agentic RAG Ready")
if st.sidebar.button("Clear Chat"):
    st.session_state.messages = []
    st.rerun()
