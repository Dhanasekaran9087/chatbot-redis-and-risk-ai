"""
Service Layer - Business Logic
Contains: RAG, File Processing, LLM, Session Management, Redis Backend
"""

from builtins import dict, str
import os
import sys
# import pysqlite3
# sys.modules["sqlite3"] =pysqlite3
import tempfile
import aiohttp
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any, List,Tuple

from fastapi import UploadFile, HTTPException
from openai import AsyncOpenAI

from genaiapp.config import settings
from genaiapp.database.models import DocumentUpdateLog
from genaiapp.utils.logger import get_logger
logger = get_logger(__name__)
# Setup path for RAG imports
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from agentic.memory.advanced_rag import (
    AdvancedRAGConfig,
    AdvancedRAGPipeline,
)
from agentic.memory.storage.redis_backend import RedisBackend
from agentic.memory.storage.base import StorageConfig, StoredEntry
from agentic.memory.storage.postgres_backend import PostgresBackend  # NEW Added
from agentic.memory.storage import redis_helpers



# =============================================================================
# REDIS BACKEND SERVICE
# =============================================================================
 #LAst CMD
class RedisBackendService:
    """Redis Backend - now just a wrapper around redis_helpers.py"""
    
    def __init__(self):
        self._initialized = False
    
    async def initialize(self):
        """Initialize Redis backend using redis_helpers"""
        if self._initialized or not settings.ENABLE_REDIS:
            return
        logger.info(f"Query Rewriting: {settings.ENABLE_QUERY_REWRITING}")
        logger.info("Initializing Redis Backend...")       
        
        try:
            # Use redis_helpers initialize function
            backend = await redis_helpers.initialize_redis_backend()
            self._initialized = backend is not None
            
            if self._initialized:
                logger.info(f"Redis Backend Ready! URL: {settings.REDIS_URL}")
            else:
                logger.warning("Redis not available, continuing without it...")
                
        except Exception as e:
            logger.error(f"Redis initialization failed: {e}", exc_info=True)
            self._initialized = False
    
    async def shutdown(self):
        """Shutdown Redis backend using redis_helpers"""
        await redis_helpers.shutdown_redis_backend()
        self._initialized = False
        logger.info("Redis Backend shutdown")
    
    @property
    def is_ready(self) -> bool:
        """Check if Redis is ready"""
        return redis_helpers.is_redis_available()
    
    async def health_check(self) -> bool:
        """Check Redis health using redis_helpers"""
        return await redis_helpers.health_check()
    
    # Chat message operations - delegate to redis_helpers
    async def save_message(
        self, 
        session_id: str, 
        role: str, 
        content: str, 
        sources: List[dict] = None
    ) -> bool:
        """Save message using redis_helpers"""
        return await redis_helpers.store_message(
            session_id=session_id,
            role=role,
            content=content,
            sources=sources
        )
    
    async def get_chat_history(self, session_id: str, limit: int = 50) -> List[dict]:
        """Get chat history using redis_helpers"""
        return await redis_helpers.get_conversation_history(
            session_id=session_id,
            limit=limit
        )
    
    async def search_relevant_context(
        self,
        session_id: str,
        query: str,
        limit: int = 5
    ) -> str:
        """Search relevant context using redis_helpers"""
        return await redis_helpers.search_relevant_context(
            session_id=session_id,
            current_query=query,
            limit=limit
        )
    
    # File upload tracking - delegate to redis_helpers
    async def save_file_upload(
        self, 
        company_id: str, 
        filename: str, 
        text_size: int
    ) -> bool:
        """Save file upload using redis_helpers"""
        # redis_helpers uses session_id, so we pass company_id as session_id
        return await redis_helpers.update_session_files(
            session_id=company_id,
            filename=filename,
            file_size=text_size
        )
    
    async def get_uploaded_files(self, session_id: str) -> List[dict]:
        """Get uploaded files using redis_helpers"""
        metadata = await redis_helpers.get_session_metadata(session_id)
        return metadata.get("uploaded_files", [])
    
    # Session management - delegate to redis_helpers
    async def clear_session(self, session_id: str) -> int:
        """Clear session using redis_helpers"""
        return await redis_helpers.clear_session_data(session_id)
    
    async def sync_session_history(self, session_id: str, chat_history: list):
        """Sync postgres history into redis cache"""
        if not self.is_ready:
            return
        
        logger.info(f"Syncing {len(chat_history)} messages to Redis for session={session_id}")
        for msg in chat_history:
            await self.save_message(
                session_id=session_id,
                role=msg.get("role", "unknown"),
                content=msg.get("content", ""),
                sources=msg.get("sources", [])
            )
    
    async def get_statistics(self) -> Dict[str, Any]:
        """Get Redis statistics using redis_helpers"""
        return await redis_helpers.get_redis_statistics()
    
    # Direct access to backend for advanced operations
    @property
    def backend(self):
        """Direct access to redis backend for advanced operations"""
        return redis_helpers.redis_backend


 #LAst CMD
# =============================================================================
# POSTGRESQL BACKEND SERVICE - NEW
# =============================================================================
 #LAst CMD
class PostgresBackendService:
    """PostgreSQL Backend for persistent chat history and session management"""
    
    def __init__(self):
        self.backend: Optional[PostgresBackend] = None
        self._initialized = False
    
    async def initialize(self):
        """Initialize PostgreSQL backend"""
        if self._initialized or not settings.ENABLE_POSTGRES:
            return
        
        logger.info("Initializing PostgreSQL Backend...")
        
        try:
            postgres_config = StorageConfig(
                postgres_url=settings.POSTGRES_URL,
                postgres_pool_size=settings.POSTGRES_POOL_SIZE,
                postgres_max_overflow=settings.POSTGRES_MAX_OVERFLOW
            )
            
            self.backend = PostgresBackend(config=postgres_config)
            await self.backend.initialize()
            
            self._initialized = True
            logger.info(f"PostgreSQL Backend Ready! URL: {settings.POSTGRES_URL}")
        except Exception as e:
            logger.error(f"PostgreSQL initialization failed: {e}", exc_info=True)
            logger.warning("Continuing without PostgreSQL...")
            self._initialized = False
    
    async def shutdown(self):
        """Shutdown PostgreSQL backend"""
        if self.backend:
            await self.backend.shutdown()
            self.backend = None
        self._initialized = False
        logger.info("PostgreSQL Backend shutdown")
    
    @property
    def is_ready(self) -> bool:
        """Check if PostgreSQL is ready"""
        return self._initialized and self.backend is not None
    
    async def health_check(self) -> bool:
        """Check PostgreSQL health"""
        if not self.backend:
            return False
        return await self.backend.health_check()
    
    # Chat message operations
    async def save_message(
        self, 
        session_id: str, 
        role: str, 
        content: str, 
        sources: List[dict] = None
    ) -> bool:
        """Save a chat message to PostgreSQL"""
        logger.debug(f"Saving {role} message to PostgreSQL for session={session_id}")
        logger.debug(f"Sources: {sources}")
        if not self.is_ready:
            logger.warning("PostgreSQL backend not initialized, skipping save_message")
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
            
            success = await self.backend.store(entry)
            if success:
                logger.info(f"Saved {role} message to PostgreSQL: {message_id}")
            return success
            
        except Exception as e:
            logger.error(f"Error saving message to PostgreSQL: {e}", exc_info=True)
            return False
    
    async def get_chat_history(self, session_id: str, limit: int = 50) -> List[dict]:
        """Retrieve chat history from PostgreSQL"""
        if not self.is_ready:
            logger.warning("PostgreSQL backend not initialized, returning empty history")
            return []
        
        try:
            entries = await self.backend.list_entries(
                agent_id=session_id,
                memory_type="chat_message",
                limit=limit
            )
            logger.debug(f"Retrieved {len(entries)} entries from PostgreSQL for session={session_id}")
            messages = []
            for entry in entries:
                messages.append({
                    "role": entry.metadata.get("role", "unknown"),
                    "content": entry.content,
                    "timestamp": entry.metadata.get("timestamp") or entry.created_at.isoformat(),
                    "sources": entry.metadata.get("sources", [])
                })
            
            # Sort by timestamp (oldest first for chat display)
            messages.sort(key=lambda x: x.get("timestamp", ""))
            
            logger.info(f"Retrieved {len(messages)} messages from PostgreSQL for session={session_id}")
            return messages
            
        except Exception as e:
            logger.error(f"Error retrieving chat history from PostgreSQL: {e}", exc_info=True)
            return []
    
    # File upload tracking
    async def save_file_upload(
        self, 
        filename: str, 
        text_size: int,
        company_id: str 
    ) -> bool:
        """Save file upload info to PostgreSQL"""
        if not self.is_ready:
            logger.warning("PostgreSQL backend not initialized, skipping save_file_upload")
            return False
        
        try:
            file_entry = StoredEntry(
                id=f"file_{uuid.uuid4().hex}",
                agent_id=company_id,
                memory_type="uploaded_file",
                content=f"Uploaded file: {filename}",
                metadata={
                    "filename": filename,
                    "size": text_size,
                    "uploaded_at": datetime.now().isoformat(),
                },
                tags=[company_id, "file_upload"],
                relevance_score=1.0,
                created_at=datetime.now(),
                last_accessed=datetime.now()
            )
            
            return await self.backend.store(file_entry)
        except Exception as e:
            logger.error(f"Error saving file upload to PostgreSQL: {e}", exc_info=True)
            return False
    
    async def get_uploaded_files(self, company_id: str = "456_company") -> List[dict]:
        """Get list of uploaded files"""
        if not self.is_ready:
            return []
        
        try:
            entries = await self.backend.list_entries(
                agent_id=company_id,
                memory_type="uploaded_file",
                limit=1000
            )
            
            files = []
            for entry in entries:
                files.append({
                    "filename": entry.metadata.get("filename"),
                    "size": entry.metadata.get("size"),
                    "uploaded_at": entry.metadata.get("uploaded_at")
                })
            
            return files
        except Exception as e:
            logger.error(f"Error retrieving uploaded files from PostgreSQL: {e}", exc_info=True)
            return []
    
    # Session management
    async def clear_session(self, session_id: str) -> int:
        """Clear all session data from PostgreSQL"""
        if not self.is_ready:
            return 0
        
        try:
            count = await self.backend.clear(agent_id=session_id)
            logger.info(f"Cleared {count} entries for session={session_id} from PostgreSQL")
            return count
        except Exception as e:
            logger.error(f"Error clearing session from PostgreSQL: {e}", exc_info=True)
            return 0
    
    async def get_statistics(self) -> Dict[str, Any]:
        """Get PostgreSQL statistics"""
        if not self.is_ready:
            return {
                "enabled": settings.ENABLE_POSTGRES,
                "connected": False,
                "initialized": False
            }
        
        try:
            stats = await self.backend.get_statistics()
            return {
                "enabled": True,
                "connected": True,
                "initialized": self._initialized,
                **stats
            }
        except Exception as e:
            return {
                "enabled": True,
                "connected": False,
                "error": str(e)
            }
 #LAst CMD

# =============================================================================
# FILE PROCESSOR SERVICE
# =============================================================================

class FileProcessorService:
    # ... existing methods ...
    
    @staticmethod
    async def extract_text_from_file(file_path: str, filename: str) -> str:
        """Extract text from file path"""
        filename_lower = file_path.lower()
        logger.info(f"Extracting text from file: {filename} at path: {file_path}")
        pages = []
        try:
            # PDF extraction
            if filename_lower.endswith('.pdf'):
                from PyPDF2 import PdfReader
                reader = PdfReader(file_path)
                for i, page in enumerate(reader.pages):

                    page_text = page.extract_text() or ""

                    if page_text.strip():
                        pages.append({
                            "text": page_text,
                            "page": i + 1,
                            "source": filename,
                            "type": "pdf"
                        })
                return pages
            # TXT extraction
            elif filename_lower.endswith('.txt'):
                with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                  text = f.read()

                pages.append({
                    "text": text.strip(),
                    "page": 1,
                    "source": filename,
                    "type": "txt"
                })

                return pages            
            # DOCX extraction
            elif filename_lower.endswith('.docx'):
                from docx import Document
                doc = Document(file_path)
                page_number = 1
                page_text = ""

                for para in doc.paragraphs:

                    if para.text.strip():
                        page_text += para.text + "\n"

                pages.append({
                    "text": page_text.strip(),
                    "page": page_number,
                    "source": filename,
                    "type": "docx"
                })

                return pages
            
            else:
                logger.warning(f"Unsupported file type for text extraction: {filename}")
                raise HTTPException(
                    status_code=400,
                    detail=f"Unsupported file type: {filename}"
                )
                
        except HTTPException:
            logger.warning(f"Text extraction failed for file: {filename}")
            raise

        except Exception as e:
            logger.error(f"Unexpected error occurred while extracting text from {filename}: {str(e)}")
            raise HTTPException(
                status_code=400,
                detail=f"Error extracting text from {filename}: {str(e)}"
            )
        
        
# =============================================================================
# FILEDOWNLOAD SERVICE
# =============================================================================
class FileDownloadService:
    """Download files from URLs"""
    BASE_STORAGE_PATH = "C:/opt" if os.name == "nt" else "/opt"

    @staticmethod
    async def download_from_url(url: str, filename: str) -> Tuple[bytes, str]:
        """
        Download file from URL
        
        Returns:
            Tuple of (file_bytes, temp_file_path)
        """
        logger.info(f"Downloading file from: {url}")
        try:
            # url = url.lstrip("/")
            # Convert "safetyRepository/abc.pdf"
            # to "/opt/safetyRepository/abc.pdf"
            url = url.lstrip("/")

            full_path = Path(FileDownloadService.BASE_STORAGE_PATH) / url         
            logger.debug(f"Resolved file path: {full_path}")
             #  Security: Prevent path traversal attack

            if not full_path.exists():
                logger.warning(f"File not found at path: {full_path}")
                raise HTTPException(
                    status_code=404,
                    detail=f"File not found in server path: {full_path}"
                )

            file_bytes = full_path.read_bytes()

            if not file_bytes:
                logger.warning(f"File exists but is empty at path: {full_path}")
                raise HTTPException(400, "File exists but is empty")

            suffix = Path(filename).suffix or full_path.suffix or ".bin"

            temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
            temp_file.write(file_bytes)
            temp_file.close()

            logger.info(f"Loaded {len(file_bytes)} bytes from {full_path}")
            logger.debug(f"Copied to temp: {temp_file.name}")

            return file_bytes, temp_file.name

        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Error reading local file: {e}", exc_info=True)
            raise HTTPException(500, f"Error reading local file: {str(e)}")
# =============================================================================
# RAG SERVICE
# =============================================================================

class RAGService:
    """RAG Pipeline Management"""
    
    def __init__(self):
        self.pipeline: Optional[AdvancedRAGPipeline] = None
        self._initialized = False
    
    async def initialize(self):
        """Initialize RAG pipeline with config"""
        if self._initialized:
            return
        
        logger.info("Initializing Advanced RAG Pipeline...")
        
        config = AdvancedRAGConfig(
            # Feature toggles
            enable_query_rewriting=settings.ENABLE_QUERY_REWRITING,
            enable_hyde=settings.ENABLE_HYDE,
            enable_hybrid_search=settings.ENABLE_HYBRID_SEARCH,
            enable_reranking=settings.ENABLE_RERANKING,
            enable_parent_child=settings.ENABLE_PARENT_CHILD,
            enable_query_expansion=settings.ENABLE_QUERY_EXPANSION,
            enable_synthesis=settings.ENABLE_SYNTHESIS,
            
            # Retrieval settings
            top_k=settings.TOP_K,
            min_relevance_score=settings.MIN_RELEVANCE,
            rerank_top_k=settings.RERANK_TOP_K,
            
            # LLM
            llm_model=settings.LLM_MODEL,
            
            # Chunking
            chunk_size=settings.CHUNK_SIZE,
            chunk_overlap=settings.CHUNK_OVERLAP,
            parent_chunk_size=settings.PARENT_CHUNK_SIZE,
            child_chunk_size=settings.CHILD_CHUNK_SIZE,
        )
        
        self.pipeline = AdvancedRAGPipeline(config)
        await self.pipeline.initialize()
        
        self._initialized = True
        logger.info("Advanced RAG Pipeline Ready!")
    
    @property
    def is_ready(self) -> bool:
        """Check if pipeline is ready"""
        return self._initialized and self.pipeline is not None
    
    async def ingest_text(self, text: str, metadata: Dict[str, Any]):
        """Ingest text into RAG"""
        if not self.is_ready:
            logger.warning("Ingestion attempted but RAG pipeline is not ready")
            raise HTTPException(503, "RAG pipeline not initialized")
        
        logger.info(f"Ingesting text with metadata: {metadata}")
        print("55455",text)
        return await self.pipeline.ingest_text(text, metadata=metadata)
    
    async def query(self, question: str, where: Dict[str, Any], llm_callback):
        """Query RAG pipeline"""
        if not self.is_ready:
            logger.warning("Query attempted but RAG pipeline is not ready")
            raise HTTPException(503, "RAG pipeline not initialized")
        
        return await self.pipeline.query(query=question, where=where, llm_callback=llm_callback)


# =============================================================================
# LLM SERVICE
# =============================================================================

class LLMService:
    """OpenAI LLM Integration with chat history support"""
    
    @staticmethod       
#LAst CMD
    async def generate_answer(context: str, question: str, chat_history: List[dict] = None, extra_memory:str="") -> str:
        logger.debug(f"Generating answer with extra_memory length: {len(extra_memory)}")
        logger.debug(f"LLM context length: {len(context)} chars")
        """Generate answer using OpenAI with chat history context"""
        client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        try:
            # Build messages with chat history
            messages = [
                {
                    "role": "system",
                    "content": f"""You are an expert assistant that answers questions based ONLY on the provided context.

Rules:
1. Only use information from the context below
3. Be specific and cite sources when possible
4. Format your answer clearly

Context:
{context}

Relevant Past Conversation (may help):
{extra_memory}
"""
                }
            ]
            logger.debug(f"Adding last {min(10, len(chat_history) if chat_history else 0)} messages from chat history to LLM context")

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
            logger.debug(f"Total messages sent to LLM: {len(messages)}")
            response = await client.chat.completions.create(
                model=settings.LLM_MODEL,
                temperature=settings.LLM_TEMPERATURE,
                max_tokens=settings.LLM_MAX_TOKENS,
                messages=messages
            )
            logger.debug("LLM response received successfully")
            return response.choices[0].message.content.strip()
        
        except Exception as e:
            logger.error(f"Error calling OpenAI: {e}", exc_info=True)
            return f"Error generating response: {str(e)}"
#LAst CMD

# =============================================================================
# SESSION SERVICE
# =============================================================================

class SessionService:
    """Session Management (in-memory fallback)"""
    
    def __init__(self):
        self._store: Dict[str, Dict[str, Any]] = {}
    
    def get_or_create(self, session_id: str) -> Dict[str, Any]:
        """Get or create session data (memory fallback)"""
        if session_id not in self._store:
            logger.info(f"Creating new in-memory session: {session_id}")
            self._store[session_id] = {
                "messages": [],
                "uploaded_files": [],
                "created_at": datetime.now().isoformat()
            }
        logger.debug(f"Session state for {session_id}: {self._store[session_id]}")
        return self._store[session_id]
    
    def clear(self, session_id: str):
        """Clear session"""
        if session_id in self._store:
            del self._store[session_id]
    
    def count(self) -> int:
        """Get session count"""
        return len(self._store)


# =============================================================================
# INSERT DOCUMENT LOG FUNCTION
# =============================================================================
class DocumentLogService:

    @staticmethod
    async def insert_document_log(
        db,
        request,
        action: str,
        old_doc=None,
        new_doc=None
    ):

        log = DocumentUpdateLog(
            org_id=request.orgId,
            document_id=request.documentId,
            action=action,
            changed_by_user_id=request.userId,
            changed_by_user_role=request.userRole,

            old_document_name=getattr(old_doc, "document_name", None) 
            if old_doc else None,
            old_document_url=getattr(old_doc, "document_url", None) 
            if old_doc else None,

            new_document_name=getattr(new_doc, "document_name", None)
            if new_doc else getattr(request, "document_name", None),

            new_document_url=getattr(new_doc, "document_url", None)
            if new_doc else str(getattr(request, "document_url", None)),

            changed_at=datetime.utcnow()
        )

        db.add(log)
# =============================================================================
# SERVICE INSTANCES
# =============================================================================

redis_backend_service = RedisBackendService()  #LAst CMD
postgres_backend_service = PostgresBackendService()  # NEW Added  #LAst CMD
file_processor = FileProcessorService()
rag_service = RAGService()
llm_service = LLMService()
session_service = SessionService()
file_download_service = FileDownloadService()
document_log_service = DocumentLogService()
