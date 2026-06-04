"""
FastAPI Server for RAG Chatbot
Wraps your Streamlit RAG logic into REST API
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
import uuid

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
from agentic.memory.storage.redis_backend import RedisBackend
from agentic.memory.storage.base import StorageConfig, StoredEntry

# FastAPI Setup 
app = FastAPI(title="RAG Chatbot API", version="1.0.0")

# Enable CORS for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000","http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

#  Global RAG Pipeline and Redis Backend
rag_pipeline = None
redis_backend = None


async def initialize_rag():
    """Initialize RAG pipeline once at startup"""
    global rag_pipeline
    
    print(" Initializing RAG Pipeline...")
    
    # Custom chunker
    chunker = create_chunker(
        strategy="recursive",
        config=ChunkerConfig(chunk_size=512, chunk_overlap=64)
    )
    print(" Chunker created:", chunker)
    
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
    print(pipeline)
    await pipeline.initialize()
    
    rag_pipeline = pipeline
    print(" RAG Pipeline Ready!")
    return pipeline


async def initialize_redis():
    """Initialize Redis backend for chat history"""
    global redis_backend
    
    print(" Initializing Redis Backend...")
    
    # Configure Redis
    redis_config = StorageConfig(
        redis_url=os.getenv("REDIS_URL", "redis://localhost:6379"),
        redis_prefix="rag_chat:",
        redis_ttl_seconds=86400 * 7  # 7 days TTL
    )
    
    redis_backend = RedisBackend(config=redis_config)
    await redis_backend.initialize()
    
    print(" Redis Backend Ready!")
    return redis_backend


# Initialize on startup
@app.on_event("startup")
async def startup_event():
    print(" Starting FastAPI Server...")
    await initialize_rag()
    await initialize_redis()


@app.on_event("shutdown")
async def shutdown_event():
    """Cleanup on shutdown"""
    if redis_backend:
        await redis_backend.shutdown()
    print("Server shutdown complete")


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


#  Helper Functions 
async def extract_text_from_file(file: UploadFile) -> str:
    """Safely extract text from PDF, TXT, DOCX on Windows without file-lock errors."""
    
    filename = file.filename.lower()
    
    try:
        # Read all bytes once (UploadFile cannot be read twice)
        file_bytes = await file.read()

        # PDF 
        if filename.endswith('.pdf'):
            from PyPDF2 import PdfReader
            
            # Create our own safe temp file
            with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
                tmp.write(file_bytes)
                temp_path = tmp.name

            # Read PDF
            try:
                reader = PdfReader(temp_path)
                text = "\n".join(page.extract_text() or "" for page in reader.pages)
            finally:
                os.remove(temp_path)  # Always clean temp file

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

        # UNSUPPORTED 
        else:
            raise ValueError(f"Unsupported file type: {filename}")

    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Error extracting text: {str(e)}"
        )


async def llm_answer(context: str, question: str, chat_history: List[dict] = None) -> str:
    """Generate answer using OpenAI with chat history context"""
    from openai import AsyncOpenAI
    
    client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    
    try:
        # Build messages with chat history
        messages = [
            {
                "role": "system", 
                "content": "You are a helpful assistant. Answer using ONLY the provided context. If you don't know, say so clearly.\n\nContext:\n" + context
            }
        ]
        
        # Add recent chat history (last 10 messages for context)
        if chat_history:
            recent_history = chat_history[-10:]  # Last 10 messages
            for msg in recent_history:
                if msg.get("role") in ["user", "assistant"]:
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
        print(" OpenAI response:", resp)
        return resp.choices[0].message.content.strip()
    except Exception as e:
        print(f" Error calling OpenAI: {e}")
        return f"Error generating response: {str(e)}"


async def save_message_to_redis(session_id: str, role: str, content: str, sources: List[dict] = None):
    """Save a chat message to Redis"""
    if not redis_backend:
        print(" Redis backend not initialized")
        return False
    
    try:
        message_id = f"{session_id}_{role}_{uuid.uuid4().hex[:8]}"
        
        entry = StoredEntry(
            id=message_id,
            agent_id=session_id,
            memory_type="chat_message",
            content=content,
            metadata={
                "role": role,
                "session_id": session_id,
                "sources": sources or [],
                "timestamp": datetime.now().isoformat()
            },
            tags=[session_id, role],
            relevance_score=1.0,
            created_at=datetime.now(),
            last_accessed=datetime.now()
        )
        print(entry)
        success = await redis_backend.store(entry)
        if success:
            print(f" Saved {role} message to Redis: {message_id}{success}")
        return success
        
    except Exception as e:
        print(f" Error saving to Redis: {e}")
        return False


async def get_chat_history(session_id: str, limit: int = 50) -> List[dict]:
    """Retrieve chat history from Redis"""
    if not redis_backend:
        print(" Redis backend not initialized")
        return []
    
    try:
        entries = await redis_backend.list_entries(
            agent_id=session_id,
            memory_type="chat_message",
            limit=limit
        )
        
        messages = []
        for entry in entries:
            messages.append({
                "role": entry.metadata.get("role", "unknown"),
                "content": entry.content,
                "timestamp": entry.metadata.get("timestamp"),
                "sources": entry.metadata.get("sources", [])
            })
        
        # Sort by timestamp (oldest first for chat display)
        messages.sort(key=lambda x: x.get("timestamp", ""))
        
        print(f" Retrieved {len(messages)} messages from Redis for session {session_id}")
        return messages
        
    except Exception as e:
        print(f" Error retrieving from Redis: {e}")
        return []


async def get_uploaded_files_count(session_id: str) -> int:
    """Get count of uploaded files for a session from Redis"""
    if not redis_backend:
        return 0
    
    try:
        entries = await redis_backend.list_entries(
            agent_id=session_id,
            memory_type="uploaded_file",
            limit=1000
        )
        return len(entries)
    except Exception as e:
        print(f" Error counting files: {e}")
        return 0


#  API Endpoints 

@app.get("/")
async def root():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "RAG Chatbot API",
        "version": "1.0.0",
        "rag_ready": rag_pipeline is not None,
        "redis_ready": redis_backend is not None
    }


@app.get("/health")
async def health():
    """Detailed health check"""
    redis_healthy = await redis_backend.health_check() if redis_backend else False
    
    return {
        "status": "healthy" if (rag_pipeline and redis_healthy) else "initializing",
        "rag_pipeline": rag_pipeline is not None,
        "redis_backend": redis_healthy,
        "timestamp": datetime.now().isoformat()
    }


@app.post("/api/upload", response_model=UploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    sessionId: str = "default"
):
    """Upload and process document"""
    print(f" Uploading file: {file.filename} for session {sessionId}")
    
    if not rag_pipeline:
        raise HTTPException(status_code=503, detail="RAG pipeline not initialized")
    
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
        
        # Save file upload info to Redis
        if redis_backend:
            file_entry = StoredEntry(
                id=f"{sessionId}_file_{uuid.uuid4().hex[:8]}",
                agent_id=sessionId,
                memory_type="uploaded_file",
                content=f"Uploaded file: {file.filename}",
                metadata={
                    "filename": file.filename,
                    "size": len(text),
                    "uploaded_at": datetime.now().isoformat(),
                    "session_id": sessionId
                },
                tags=[sessionId, "file_upload"],
                relevance_score=1.0,
                created_at=datetime.now(),
                last_accessed=datetime.now()
            )
            await redis_backend.store(file_entry)
        
        print(f" Successfully ingested: {file.filename}")
        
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
    """Chat endpoint - query RAG pipeline with Redis history"""
    if not rag_pipeline:
        raise HTTPException(status_code=503, detail="RAG pipeline not initialized")
    
    print(f" Query from {request.userId}: {request.message}")
    
    try:
        # Check if documents uploaded
        files_count = await get_uploaded_files_count(request.sessionId)
        if files_count == 0:
            reply = "Please upload documents first before asking questions."
            await save_message_to_redis(request.sessionId, "user", request.message)
            await save_message_to_redis(request.sessionId, "assistant", reply)
            
            return ChatResponse(
                reply=reply,
                sources=[],
                intent="no_documents",
                confidence=1.0,
                timestamp=datetime.now().isoformat(),
                sessionId=request.sessionId
            )
        
        # Get chat history from Redis BEFORE querying
        chat_history = await get_chat_history(request.sessionId, limit=50)
        print(f" Retrieved {chat_history} previous messages")
        
        # Query RAG pipeline with history-aware callback
        result = await rag_pipeline.query(
            request.message, 
            llm_callback=lambda context, question: llm_answer(context, question, chat_history)
        )
        print(f"RAG result: {result}")
        
        # Format sources
        sources = []
        if hasattr(result, "context") and result.context:
            chunks = result.context.chunks
            scores = result.context.scores

            # Pair chunk + score correctly
            for chunk, score in list(zip(chunks, scores))[:6]:
                metadata = getattr(chunk, "metadata", {}) or {}
                sources.append({
                    "source": metadata.get("source", "Unknown"),
                    "score": float(score),
                    "content": chunk.content[:500]
                })
        
        # Save to Redis AFTER generating response
        await save_message_to_redis(request.sessionId, "user", request.message)
        await save_message_to_redis(request.sessionId, "assistant", result.answer, sources)
        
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
    """Get session data including chat history from Redis"""
    chat_history = await get_chat_history(session_id)
    files_count = await get_uploaded_files_count(session_id)
    
    return {
        "sessionId": session_id,
        "messageCount": len(chat_history),
        "messages": chat_history,
        "uploadedFilesCount": files_count,
        "timestamp": datetime.now().isoformat()
    }


@app.delete("/api/session/{session_id}")
async def clear_session(session_id: str):
    """Clear session data from Redis"""
    if not redis_backend:
        raise HTTPException(status_code=503, detail="Redis backend not initialized")
    
    try:
        count = await redis_backend.clear(agent_id=session_id)
        print(f" Cleared {count} entries for session {session_id}")
        
        return {
            "status": "success", 
            "message": f"Session {session_id} cleared",
            "entries_deleted": count
        }
    except Exception as e:
        print(f" Error clearing session: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/feedback")
async def feedback(data: dict):
    """Receive user feedback"""
    print(f" Feedback: {data}")
    return {"status": "success", "message": "Feedback received"}


# Run Server 
if __name__ == "__main__":
    import uvicorn
    print("\n" + "="*60)
    print("🚀 Starting FastAPI RAG Server")
    print("="*60)
    print("Server: http://localhost:8000")
    print("Docs: http://localhost:8000/docs")
    print("Health: http://localhost:8000/health")
    print("="*60 + "\n")
    
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=8000,
        reload=True
    )