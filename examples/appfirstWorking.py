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
# FastAPI Setup 
app = FastAPI(title="RAG Chatbot API", version="1.0.0")

# Enable CORS for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3001","http://localhost:5173","https://brillersys.net/"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

#  Global RAG Pipeline
rag_pipeline = None
session_store = {}  # Store sessions: {session_id: {messages: [], uploaded_files: []}}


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
    # asyncio.run(vector_store.initialize())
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

    # asyncio.run(pipeline.initialize())
    await pipeline.initialize()

    
    rag_pipeline = pipeline
    print("✅ RAG Pipeline Ready!")
    return pipeline


# Initialize on startup
@app.on_event("startup")
async def startup_event():
    print("first1")
    await initialize_rag()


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
import os
import tempfile
from fastapi import UploadFile, HTTPException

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



async def llm_answer(context: str, question: str) -> str:
    """Generate answer using OpenAI"""
    from openai import AsyncOpenAI
    
    client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    
    try:
        resp = await client.chat.completions.create(
            model="gpt-4o-mini",
            temperature=0.1,
            messages=[
                {
                    "role": "system", 
                    "content": "You are a helpful assistant. Answer using ONLY the provided context. If you don't know, say so clearly.\n\nContext:\n" + context
                },
                {"role": "user", "content": question}
            ]
        )
        print(" OpenAI response:", resp)
        return resp.choices[0].message.content.strip()
    except Exception as e:
        print(f"Error calling OpenAI: {e}")
        return f"Error generating response: {str(e)}"


def get_or_create_session(session_id: str) -> dict:
    """Get or create session data"""
    if session_id not in session_store:
        print(f"Creating new session: {session_id} {session_store}")
        session_store[session_id] = {
            "messages": [],
            "uploaded_files": [],
            "created_at": datetime.now().isoformat()
        }
        
    return session_store[session_id]



#  API Endpoints 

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
    print (f" Uploading file: {file} {sessionId}")
    """
    Upload and process document
    Endpoint: POST /api/upload

    """
    if not rag_pipeline:
        raise HTTPException(status_code=503, detail="RAG pipeline not initialized")
    
    print(f" Uploading file: {file.filename}")
    
    try:
        # Extract text from filet
        text = await extract_text_from_file(file)
        if not text.strip():
            raise HTTPException(status_code=400, detail="File is empty or unreadable")
        
        # Ingest into RAG pipeline
        await rag_pipeline.ingest_text(
            text, 
            metadata={"source": file.filename, "session_id": sessionId}
        )
        
        # Update session
        session = get_or_create_session(sessionId)
        session["uploaded_files"].append({
            "filename": file.filename,
            "size": len(text),
            "uploaded_at": datetime.now().isoformat()
        })
        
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
    """
    Chat endpoint - query RAG pipeline
    Endpoint: POST /api/chat
    """
    if not rag_pipeline:
        raise HTTPException(status_code=503, detail="RAG pipeline not initialized")
    
    print(f" Query from {request.userId}: {request.message}")
    
    try:
        # Get session
        session = get_or_create_session(request.sessionId)
        
        # Check if documents uploaded
        if not session["uploaded_files"]:
            return ChatResponse(
                reply="Please upload documents first before asking questions.",
                sources=[],
                intent="no_documents",
                confidence=1.0,
                timestamp=datetime.now().isoformat(),
                sessionId=request.sessionId
            )
        
        # Query RAG pipeline
        result = await rag_pipeline.query(
            request.message, 
            # filters={"session_id": request.sessionId},
            llm_callback=llm_answer
        )
        print(f" RAG result: {result}")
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
            "score": float(score),  # Correct score
            "content": chunk.content[:500]
        })
        # if hasattr(result, "sources") and result.sources:
        #     for src in result.sources[:6]:
        #         if isinstance(src, dict):
        #             sources.append({
        #                 "source": src.get("source", "Unknown"),
        #                 "score": src.get("score", 0),
        #                 "content": src.get("content", "")[:400]
        #             })
        #         else:
        #             sources.append({
        #                 "source": getattr(src, "source", "Unknown"),
        #                 "score": getattr(src, "score", 0),
        #                 "content": getattr(src, "content", "")[:400]
        #             })
        
        # Add to session history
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
        print(f" Session updated, total messages: {session}")      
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


# Run Server 
if __name__ == "__main__":
    import uvicorn
    print("\n" + "="*60)
    print(" Starting FastAPI RAG Server")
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