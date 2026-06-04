"""
FastAPI Server for Advanced RAG Chatbot
Complete conversion from Streamlit with full chatbot integration

Requirements:
    pip install fastapi uvicorn python-multipart PyPDF2 python-docx
    pip install openai chromadb sentence-transformers rank-bm25 python-dotenv

Usage:
    export OPENAI_API_KEY="your-api-key"
    uvicorn app:app --reload --port 8989
"""

import os
import asyncio
import tempfile
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Dict, Any

from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

load_dotenv()

# Import Advanced RAG components
import sys
# import pysqlite3
# sys.modules["sqlite3"] =pysqlite3
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from agentic.memory.advanced_rag import (
    AdvancedRAGConfig,
    AdvancedRAGPipeline,
)


# =============================================================================
# CONFIGURATION - Same as Streamlit
# =============================================================================

# Feature toggles - adjust based on your needs
ENABLE_QUERY_REWRITING = True
ENABLE_HYDE = True
ENABLE_HYBRID_SEARCH = True
ENABLE_RERANKING = False  # Set True if sentence-transformers installed
ENABLE_PARENT_CHILD = True
ENABLE_QUERY_EXPANSION = True
ENABLE_SYNTHESIS = True

# Retrieval settings
TOP_K = 15
MIN_RELEVANCE = 0.0  # RRF scores are very low (~0.01), so disable threshold
RERANK_TOP_K = 5

# LLM settings
LLM_MODEL = "gpt-4o-mini"


# =============================================================================
# FASTAPI SETUP
# =============================================================================

app = FastAPI(title="RAG Chatbot API", version="1.0.0")

# Enable CORS for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3001",
        "http://localhost:3000",
        "http://localhost:5173",
        "https://brillersys.net/",
        "http://localhost:8989",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =============================================================================
# GLOBAL STATE
# =============================================================================

rag_pipeline = None
session_store = {}  # Store sessions: {session_id: {messages: [], uploaded_files: []}}


# =============================================================================
# PYDANTIC MODELS
# =============================================================================

class ChatRequest(BaseModel):
    message: str
    userId: Optional[str] = "anonymous"
    sessionId: Optional[str] = "default"


class ChatResponse(BaseModel):
    reply: str
    sources: Optional[List[dict]] = []
    intent: Optional[str] = "query"
    confidence: Optional[float] = 0.9
    timestamp: str
    sessionId: str


class UploadResponse(BaseModel):
    status: str
    message: str
    filename: str
    sessionId: str


# =============================================================================
# INITIALIZATION
# =============================================================================

async def initialize_rag():
    """Initialize Advanced RAG pipeline - Same config as Streamlit"""
    global rag_pipeline
    
    
    config = AdvancedRAGConfig(
        # Feature toggles (same as Streamlit)
        enable_query_rewriting=ENABLE_QUERY_REWRITING,
        enable_hyde=ENABLE_HYDE,
        enable_hybrid_search=ENABLE_HYBRID_SEARCH,
        enable_reranking=ENABLE_RERANKING,
        enable_parent_child=ENABLE_PARENT_CHILD,
        enable_query_expansion=ENABLE_QUERY_EXPANSION,
        enable_synthesis=ENABLE_SYNTHESIS,
        
        # Retrieval settings (same as Streamlit)
        top_k=TOP_K,
        min_relevance_score=MIN_RELEVANCE,
        rerank_top_k=RERANK_TOP_K,
        
        # LLM
        llm_model=LLM_MODEL,
        
        # Chunking - smaller for better matching (same as Streamlit)
        chunk_size=256,
        chunk_overlap=64,
        parent_chunk_size=1024,
        child_chunk_size=256,
    )
    
    pipeline = AdvancedRAGPipeline(config)
    await pipeline.initialize()
    
    rag_pipeline = pipeline
    print("✅ Advanced RAG Pipeline Ready!")
    
    return pipeline


@app.on_event("startup")
async def startup_event():
    """Initialize on startup"""
    print("first1")
    await initialize_rag()


# =============================================================================
# HELPER FUNCTIONS
# =============================================================================

async def extract_text_from_file(file: UploadFile) -> str:
    """
    Extract text from PDF, TXT, DOCX files
    Same logic as Streamlit app
    """
    filename = file.filename.lower()
    
    try:
        file_bytes = await file.read()
        
        # PDF extraction - SAME AS STREAMLIT
        if filename.endswith('.pdf'):
            from PyPDF2 import PdfReader
            
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                tmp.write(file_bytes)
                temp_path = tmp.name
            
            try:
                reader = PdfReader(temp_path)
                text = "\n".join(
                    page.extract_text() or "" 
                    for page in reader.pages
                )
            finally:
                os.remove(temp_path)
            
            return text
        
        # TXT extraction - SAME AS STREAMLIT
        elif filename.endswith('.txt'):
            return file_bytes.decode("utf-8", errors="ignore")
        
        # DOCX extraction - SAME AS STREAMLIT
        elif filename.endswith('.docx'):
            from docx import Document
            
            with tempfile.NamedTemporaryFile(delete=False, suffix=".docx") as tmp:
                tmp.write(file_bytes)
                temp_path = tmp.name
            
            try:
                doc = Document(temp_path)
                text = "\n".join(p.text for p in doc.paragraphs)
            finally:
                os.remove(temp_path)
            
            return text
        
        else:
            raise ValueError(f"Unsupported file type: {filename}")
    
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Error extracting text from {filename}: {str(e)}"
        )


async def llm_answer(context: str, query: str) -> str:
    """
    Generate answer using OpenAI
    SAME LOGIC AS STREAMLIT'S llm_callback
    """
    from openai import AsyncOpenAI
    
    client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    
    try:
        response = await client.chat.completions.create(
            model=LLM_MODEL,
            temperature=0.2,
            max_tokens=1000,
            messages=[
                {
                    "role": "system",
                    "content": f"""You are an expert assistant that answers questions based ONLY on the provided context.

Rules:
1. Only use information from the context below
2. If the context doesn't contain the answer, say so clearly
3. Be specific and cite sources when possible
4. Format your answer clearly

Context:
{context}"""
                },
                {"role": "user", "content": query}
            ]
        )
        
        return response.choices[0].message.content.strip()
    
    except Exception as e:
        print(f"❌ Error calling OpenAI: {e}")
        return f"Error generating response: {str(e)}"


def get_or_create_session(session_id: str) -> Dict[str, Any]:
    """Get or create session data"""
    if session_id not in session_store:
        print(f"📝 Creating new session: {session_id}")
        session_store[session_id] = {
            "messages": [],
            "uploaded_files": [],
            "created_at": datetime.now().isoformat()
        }
    
    return session_store[session_id]


# =============================================================================
# API ENDPOINTS
# =============================================================================

@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "RAG Chatbot API",
        "version": "1.0.0",
        "rag_ready": rag_pipeline is not None
    }


@app.get("/health")
async def health():
    """Detailed health check"""
    return {
        "status": "healthy" if rag_pipeline else "initializing",
        "rag_pipeline": rag_pipeline is not None,
        "active_sessions": len(session_store),
        "timestamp": datetime.now().isoformat()
    }


@app.post("/api/upload", response_model=UploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    sessionId: str = "default"
):
    print(f" Uploading file: {file} {sessionId}")
    """
    Upload and process document
    Endpoint: POST /api/upload
    SAME LOGIC AS STREAMLIT FILE UPLOADER
    """
    if not rag_pipeline:
        raise HTTPException(status_code=503, detail="RAG pipeline not initialized")
    
    print(f" Uploading file: {file.filename}")
    
    try:
        # Extract text from file - SAME AS STREAMLIT
        text = await extract_text_from_file(file)
        if not text.strip():
            raise HTTPException(status_code=400, detail="File is empty or unreadable")
        
        # Ingest into RAG pipeline - SAME AS STREAMLIT
        chunk_ids = await rag_pipeline.ingest_text(
            text, 
            metadata={"source": file.filename, "session_id": sessionId}
        )
        
        # Update session
        session = get_or_create_session(sessionId)
        session["uploaded_files"].append({
            "filename": file.filename,
            "size": len(text),
            "chunks": len(chunk_ids),
            "uploaded_at": datetime.now().isoformat()
        })
        
        print(f" Successfully ingested: {file.filename} ({len(chunk_ids)} chunks)")
        
        return UploadResponse(
            status="success",
            message=f"Successfully uploaded {file.filename}",
            filename=file.filename,
            sessionId=sessionId
        )
        
    except Exception as e:
        print(f" Error uploading file: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Chat endpoint - query RAG pipeline
    Endpoint: POST /api/chat
    COMPLETE CHATBOT INTEGRATION FROM STREAMLIT
    """
    if not rag_pipeline:
        raise HTTPException(status_code=503, detail="RAG pipeline not initialized")
    
    print(f" Query from {request.userId}: {request.message}")
    
    try:
        # Get session
        session = get_or_create_session(request.sessionId)
        
        # Check if documents uploaded - SAME AS STREAMLIT
       
        
        # Query RAG pipeline - SAME AS STREAMLIT
        result = await rag_pipeline.query(
            request.message, 
            llm_callback=llm_answer  # Uses IDENTICAL logic to Streamlit
        )
        print(f" RAG result: {result}")
        
        # Format sources - Extract unique sources SAME AS STREAMLIT
        sources = []
        unique_sources = set()
        
        if hasattr(result, "context") and result.context:
            chunks = result.context.chunks
            scores = result.context.scores

            # Pair chunk + score correctly
            for chunk, score in list(zip(chunks, scores))[:1]:
                metadata = getattr(chunk, "metadata", {}) or {}
                source_name = metadata.get("source", "Unknown")
                
                # Track unique sources
                unique_sources.add(source_name)
                
                # Add source with details
                sources.append({
                    "source": source_name,
                    "score": float(score),
                    "content": chunk.content[:500]
                })
        
        # Add to session history - SAME AS STREAMLIT
        session["messages"].append({
            "role": "user",
            "content": request.message,
            "timestamp": datetime.now().isoformat()
        })
        session["messages"].append({
            "role": "assistant",
            "content": result.answer,
            "timestamp": datetime.now().isoformat()
        })
        
        print(f" Session updated, total messages: {len(session['messages'])}")
        print(f" Generated response with {len(sources)} sources")
        
        return ChatResponse(
            reply=result.answer,
            sources=sources,
            intent="query",
            confidence=0.9,
            timestamp=datetime.now().isoformat(),
            sessionId=request.sessionId
        )
        
    except Exception as e:
        print(f" Error processing query: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/session/{session_id}")
async def get_session(session_id: str):
    """Get session data"""
    session = get_or_create_session(session_id)
    return {
        "sessionId": session_id,
        "messageCount": len(session["messages"]),
        "uploadedFiles": session["uploaded_files"],
        "createdAt": session["created_at"]
    }


@app.delete("/api/session/{session_id}")
async def clear_session(session_id: str):
    """Clear session data"""
    if session_id in session_store:
        del session_store[session_id]
        
    return {"status": "success", "message": f"Session {session_id} cleared"}


@app.post("/api/feedback")
async def feedback(data: dict):
    """Receive user feedback"""
    print(f" Feedback: {data}")
    return {"status": "success", "message": "Feedback received"}


# =============================================================================
# RUN SERVER
# =============================================================================

if __name__ == "__main__":
    import uvicorn
    print("\n" + "="*60)
    print(" Starting Advanced RAG FastAPI Server")
    print("="*60)
    print("Features enabled:")
    print(f"  ✅ Query Rewriting: {ENABLE_QUERY_REWRITING}")
    print(f"  ✅ HyDE: {ENABLE_HYDE}")
    print(f"  ✅ Hybrid Search: {ENABLE_HYBRID_SEARCH}")
    print(f"  ✅ Re-ranking: {ENABLE_RERANKING}")
    print(f"  ✅ Parent-Child: {ENABLE_PARENT_CHILD}")
    print(f"  ✅ Query Expansion: {ENABLE_QUERY_EXPANSION}")
    print(f"  ✅ Synthesis: {ENABLE_SYNTHESIS}")
    print("="*60)
    print("Server: http://localhost:8989")
    print("Docs: http://localhost:8989/docs")
    print("Health: http://localhost:8989/health")
    print("="*60 + "\n")
    
    uvicorn.run(
        "examples.app:app",
        host="0.0.0.0",
        port=8989,
        reload=True
    )