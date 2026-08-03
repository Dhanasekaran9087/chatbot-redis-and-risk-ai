"""
Pydantic Models for Request/Response
"""

from typing import List, Optional
from pydantic import BaseModel,Field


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


class UploadRequest(BaseModel):
    """Upload request with all parameters"""
    userId: str
    userRole: str
    orgId: str
    documentId: str
    documentUrl: str
    documentName: str


class UploadResponse(BaseModel):
    status: str
    message: str
    document_id: str
    document_name: str
    chunk_count: int
    file_size: int

class HealthResponse(BaseModel):
    status: str
    rag_pipeline: bool
    active_sessions: int
    timestamp: str
     #LAst CMD
    redis_backend: Optional[bool] = None  # Add Redis health status new line 
    postgres_backend: Optional[bool] = None  # Add PostgreSQL health status new line
    session_id: Optional[str] = None
    org_id: Optional[str] = None
     #LAst CMD

class DeleteFileRequest(BaseModel):
    documentId: str
    userRole: str
    orgId: str 
    userId: str  

class ReplaceFileRequest(BaseModel):
    documentId: str
    documentUrl: str
    documentName: str
    userRole: str
    orgId: str
    userId: str
