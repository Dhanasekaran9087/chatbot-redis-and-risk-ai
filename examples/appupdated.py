"""
FastAPI Server for RAG Chatbot with Redis Integration
Complete version - Ready to use!

Changes from your original:
- Added Redis backend for conversation memory
- Uses conversation history for better context
- Fallback to in-memory if Redis unavailable
- Better follow-up question handling

Run: uvicorn app:app --reload --port 8000
"""

import os
import asyncio
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional
from pathlib import Path
from dotenv import load_dotenv
import tempfile
from datetime import datetime

load_dotenv()

# Import your RAG components
import sys
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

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

# Import Redis helpers
from agentic.memory.storage import redis_helpers
# FastAPI Setup 
app = FastAPI(title="RAG Chatbot API with Redis", version="2.0.0")

# Enable CORS for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000","http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global RAG Pipeline
rag_pipeline = None
session_store = {}  # Fallback storage if Redis unavailable


async def initialize_rag():
    """Initialize RAG pipeline once at startup"""
    global rag_pipeline
    
    print("🔧 Initializing RAG Pipeline...")
    
    # Custom chunker
    chunker = create_chunker(
        strategy="recursive",
        config=ChunkerConfig(chunk_size=512, chunk_overlap=64)
    )
    print("✅ Chunker created")
    
    # Custom embedding model
    embedding_model = create_embedding_model(
        provider="openai",
        config=EmbeddingConfig(model_name="text-embedding-3-small")
    )
    
    # Persistent vector store
    vector_store = create_vector_store(
        store_type="chroma",
        config=VectorStoreConfig(
            collection_name="rag_documents",
            persist_directory="./chroma_db",
        )
    )
    await vector_store.initialize()
    
    # RAG config
    config = RAGConfig(top_k=6, min_relevance_score=0.2)
    
    # Full pipeline
    pipeline = RAGPipeline(
        config=config,
        chunker=chunker,
        embedding_model=embedding_model,
        vector_store=vector_store,
    )
    
    await pipeline.initialize()
    
    rag_pipeline = pipeline
    print("✅ RAG Pipeline Ready!")
    return pipeline


# ============================================
# CHANGED: Initialize Redis on startup
# ============================================
@app.on_event("startup")
async def startup_event():
    print("\n" + "="*60)
    print("🚀 Starting RAG Chatbot Server with Redis")
    print("="*60)
    
    # Initialize Redis (non-blocking if fails)
    await redis_helpers.initialize_redis_backend()
    
    # Initialize RAG
    await initialize_rag()
    
    print("="*60 + "\n")


# ============================================
# NEW: Shutdown handler
# ============================================
@app.on_event("shutdown")
async def shutdown_event():
    await redis_helpers.shutdown_redis_backend()
    print("👋 Server shutdown complete")


# Request/Response Models 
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


# Helper Functions 
async def extract_text_from_file(file: UploadFile) -> str:
    """Safely extract text from PDF, TXT, DOCX"""
    
    filename = file.filename.lower()
    
    try:
        # Read all bytes once
        file_bytes = await file.read()

        # PDF 
        if filename.endswith('.pdf'):
            from PyPDF2 import PdfReader
            
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                tmp.write(file_bytes)
                temp_path = tmp.name

            try:
                reader = PdfReader(temp_path)
                text = "\n".join(page.extract_text() or "" for page in reader.pages)
            finally:
                os.remove(temp_path)

            return text

        # TXT 
        elif filename.endswith('.txt'):
            return file_bytes.decode("utf-8", errors="ignore")

        # DOCX 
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
            detail=f"Error extracting text: {str(e)}"
        )


# ============================================
# CHANGED: LLM with conversation context
# ============================================
async def llm_answer_with_context(
    context: str,
    question: str,
    conversation_history: List[dict] = None
) -> str:
    """
    Generate answer using OpenAI with conversation context
    
    This now includes conversation history for better answers!
    """
    from openai import AsyncOpenAI
    
    client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    
    try:
        # Build messages with history
        messages = [
            {
                "role": "system", 
                "content": (
                    "You are a helpful assistant. Answer using the provided context "
                    "from documents and previous conversation. Be concise and accurate.\n\n"
                    f"Document Context:\n{context}"
                )
            }
        ]
        
        # Add conversation history (last 5 messages)
        if conversation_history:
            for msg in conversation_history[-5:]:
                messages.append({
                    "role": msg["role"],
                    "content": msg["content"]
                })
        
        # Add current question
        messages.append({"role": "user", "content": question})
        
        resp = await client.chat.completions.create(
            model="gpt-4o-mini",
            temperature=0.1,
            messages=messages
        )
        
        print("✅ OpenAI response received")
        return resp.choices[0].message.content.strip()
        
    except Exception as e:
        print(f"❌ Error calling OpenAI: {e}")
        return f"Error generating response: {str(e)}"


def get_or_create_session(session_id: str) -> dict:
    """Get or create session data (fallback if Redis unavailable)"""
    if session_id not in session_store:
        print(f"📝 Creating new in-memory session: {session_id}")
        session_store[session_id] = {
            "messages": [],
            "uploaded_files": [],
            "created_at": datetime.now().isoformat()
        }
    return session_store[session_id]


# ============================================
# API Endpoints 
# ============================================

@app.get("/")
async def root():
    """Health check endpoint"""
    redis_available = redis_helpers.is_redis_available()
    
    return {
        "status": "healthy",
        "service": "RAG Chatbot API with Redis",
        "version": "2.0.0",
        "rag_ready": rag_pipeline is not None,
        "redis_connected": redis_available,
        "storage_mode": "redis" if redis_available else "in-memory"
    }


@app.get("/health")
async def health():
    """Detailed health check"""
    redis_stats = await redis_helpers.get_redis_statistics()
    
    return {
        "status": "healthy" if rag_pipeline else "initializing",
        "rag_pipeline": rag_pipeline is not None,
        "redis": redis_stats,
        "timestamp": datetime.now().isoformat()
    }


# ============================================
# CHANGED: Upload with Redis storage
# ============================================
@app.post("/api/upload", response_model=UploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    sessionId: str = "default"
):
    """Upload and process document"""
    if not rag_pipeline:
        raise HTTPException(status_code=503, detail="RAG pipeline not initialized")
    
    print(f"📤 Uploading file: {file.filename} (Session: {sessionId})")
    
    try:
        # Extract text from file
        text = await extract_text_from_file(file)
        if not text.strip():
            raise HTTPException(status_code=400, detail="File is empty or unreadable")
        
        # Ingest into RAG pipeline
        await rag_pipeline.ingest_text(
            text, 
            metadata={"source": file.filename, "session_id": sessionId}
        )
        
        # Store in Redis if available, otherwise fallback to in-memory
        if redis_helpers.is_redis_available():
            await redis_helpers.update_session_files(
                sessionId,
                file.filename,
                len(text)
            )
            await redis_helpers.store_message(
                session_id=sessionId,
                role="system",
                content=f"User uploaded document: {file.filename}",
                metadata={"event": "document_upload", "filename": file.filename}
            )
            print("✅ Stored in Redis")
        else:
            # Fallback to in-memory
            session = get_or_create_session(sessionId)
            session["uploaded_files"].append({
                "filename": file.filename,
                "size": len(text),
                "uploaded_at": datetime.now().isoformat()
            })
            print("✅ Stored in memory (Redis not available)")
        
        print(f"✅ Successfully ingested: {file.filename}")
        
        return UploadResponse(
            status="success",
            message=f"Successfully uploaded {file.filename}",
            filename=file.filename,
            sessionId=sessionId
        )
        
    except Exception as e:
        print(f"❌ Error uploading file: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================
# CHANGED: Chat with Redis context
# ============================================
@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """
    Chat endpoint with conversation memory
    
    This now uses Redis to maintain conversation context!
    """
    if not rag_pipeline:
        raise HTTPException(status_code=503, detail="RAG pipeline not initialized")
    
    print(f"💬 Query from {request.userId} (Session: {request.sessionId}): {request.message}")
    
    try:
        # Get session metadata (Redis or fallback)
        if redis_helpers.is_redis_available():
            session_meta = await redis_helpers.get_session_metadata(request.sessionId)
            print(f"📊 Using Redis for session {request.sessionId}")
        else:
            session = get_or_create_session(request.sessionId)
            session_meta = {"uploaded_files": session["uploaded_files"]}
            print(f"📊 Using in-memory for session {request.sessionId}")
        
        # Check if documents uploaded
        if not session_meta.get("uploaded_files"):
            response_text = "Please upload documents first before asking questions."
            
            # Store exchange
            if redis_helpers.is_redis_available():
                await redis_helpers.store_message(request.sessionId, "user", request.message)
                await redis_helpers.store_message(request.sessionId, "assistant", response_text)
            else:
                session = get_or_create_session(request.sessionId)
                session["messages"].extend([
                    {"role": "user", "content": request.message, "timestamp": datetime.now().isoformat()},
                    {"role": "assistant", "content": response_text, "timestamp": datetime.now().isoformat()}
                ])
            
            return ChatResponse(
                reply=response_text,
                sources=[],
                intent="no_documents",
                confidence=1.0,
                timestamp=datetime.now().isoformat(),
                sessionId=request.sessionId
            )
        
        # Get conversation history
        if redis_helpers.is_redis_available():
            conversation_history = await redis_helpers.get_conversation_history(
                request.sessionId, 
                limit=10
            )
            relevant_context = await redis_helpers.search_relevant_context(
                request.sessionId,
                request.message,
                limit=3
            )
            print(f"🔍 Retrieved {len(conversation_history)} messages from history")
        else:
            session = get_or_create_session(request.sessionId)
            conversation_history = session["messages"][-10:]
            relevant_context = ""
            print(f"🔍 Using {len(conversation_history)} messages from memory")
        
        # Query RAG pipeline
        result = await rag_pipeline.query(request.message)
        print(f"📚 RAG query completed")
        
        # Build context
        document_context = ""
        if hasattr(result, "context") and result.context:
            document_context = "\n\n".join([
                chunk.content for chunk in result.context.chunks[:6]
            ])
        
        if relevant_context:
            document_context += f"\n\nRelevant Past Conversation:\n{relevant_context}"
            print(f"✨ Added relevant past context")
        
        # Generate answer with context
        answer = await llm_answer_with_context(
            context=document_context,
            question=request.message,
            conversation_history=conversation_history
        )
        
        # Format sources
        sources = []
        if hasattr(result, "context") and result.context:
            chunks = result.context.chunks
            scores = result.context.scores
            
            for chunk, score in list(zip(chunks, scores))[:6]:
                metadata = getattr(chunk, "metadata", {}) or {}
                sources.append({
                    "source": metadata.get("source", "Unknown"),
                    "score": float(score),
                    "content": chunk.content[:500]
                })
        
        # Store exchange
        if redis_helpers.is_redis_available():
            await redis_helpers.store_message(
                session_id=request.sessionId,
                role="user",
                content=request.message
            )
            await redis_helpers.store_message(
                session_id=request.sessionId,
                role="assistant",
                content=answer,
                sources=sources
            )
        else:
            session = get_or_create_session(request.sessionId)
            session["messages"].extend([
                {"role": "user", "content": request.message, "timestamp": datetime.now().isoformat()},
                {"role": "assistant", "content": answer, "timestamp": datetime.now().isoformat()}
            ])
        
        print(f"✅ Response generated with {len(sources)} sources, {len(conversation_history)} context messages")
        
        return ChatResponse(
            reply=answer,
            sources=sources,
            intent="query",
            confidence=0.9,
            timestamp=datetime.now().isoformat(),
            sessionId=request.sessionId
        )
        
    except Exception as e:
        print(f"❌ Error processing query: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/session/{session_id}")
async def get_session(session_id: str):
    """Get session data"""
    
    if redis_helpers.is_redis_available():
        metadata = await redis_helpers.get_session_metadata(session_id)
        messages = await redis_helpers.get_conversation_history(session_id, limit=50)
        message_count = await redis_helpers.get_message_count(session_id)
        
        return {
            "sessionId": session_id,
            "messageCount": message_count,
            "uploadedFiles": metadata.get("uploaded_files", []),
            "messages": messages,
            "createdAt": metadata.get("created_at", datetime.now().isoformat()),
            "storage": "redis"
        }
    else:
        session = get_or_create_session(session_id)
        return {
            "sessionId": session_id,
            "messageCount": len(session["messages"]),
            "uploadedFiles": session["uploaded_files"],
            "messages": session["messages"],
            "createdAt": session["created_at"],
            "storage": "in-memory"
        }


@app.get("/api/session/{session_id}/history")
async def get_session_history(session_id: str, limit: int = 20):
    """Get conversation history only"""
    
    if redis_helpers.is_redis_available():
        messages = await redis_helpers.get_conversation_history(session_id, limit=limit)
        return {
            "sessionId": session_id,
            "messages": messages,
            "count": len(messages),
            "storage": "redis"
        }
    else:
        session = get_or_create_session(session_id)
        messages = session["messages"][-limit:]
        return {
            "sessionId": session_id,
            "messages": messages,
            "count": len(messages),
            "storage": "in-memory"
        }


@app.delete("/api/session/{session_id}")
async def clear_session(session_id: str):
    """Clear session data"""
    
    if redis_helpers.is_redis_available():
        count = await redis_helpers.clear_session_data(session_id)
        return {
            "status": "success",
            "message": f"Session {session_id} cleared from Redis",
            "messages_deleted": count,
            "storage": "redis"
        }
    else:
        if session_id in session_store:
            count = len(session_store[session_id]["messages"])
            del session_store[session_id]
        else:
            count = 0
        return {
            "status": "success",
            "message": f"Session {session_id} cleared from memory",
            "messages_deleted": count,
            "storage": "in-memory"
        }


@app.get("/api/stats")
async def get_stats():
    """Get system statistics"""
    stats = {
        "timestamp": datetime.now().isoformat(),
        "rag_pipeline": rag_pipeline is not None,
        "storage_mode": "redis" if redis_helpers.is_redis_available() else "in-memory"
    }
    
    if redis_helpers.is_redis_available():
        redis_stats = await redis_helpers.get_redis_statistics()
        stats["redis"] = redis_stats
    else:
        stats["in_memory_sessions"] = len(session_store)
    
    return stats


@app.post("/api/feedback")
async def feedback(data: dict):
    """Receive user feedback"""
    print(f"📝 Feedback: {data}")
    
    # Store feedback in Redis if available
    if redis_helpers.is_redis_available() and data.get("sessionId"):
        await redis_helpers.store_message(
            session_id=data["sessionId"],
            role="system",
            content=f"User feedback: {data.get('feedback', 'N/A')}",
            metadata={"event": "feedback", **data}
        )
    
    return {"status": "success", "message": "Feedback received"}


# Run Server 
if __name__ == "__main__":
    import uvicorn
    print("\n" + "="*60)
    print("🚀 Starting FastAPI RAG Server with Redis")
    print("="*60)
    print("📡 Server: http://localhost:8000")
    print("📚 Docs: http://localhost:8000/docs")
    print("💚 Health: http://localhost:8000/health")
    print("="*60 + "\n")
    
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )