"""
Controller Layer - Request Orchestration
Handles request flow and calls services
"""

from datetime import datetime
from typing import List
from rich import print
from sqlalchemy.ext.asyncio import AsyncSession

from fastapi import UploadFile, HTTPException
from genaiapp.database.models import DocumentUpload, Company
from sqlalchemy import select

from genaiapp.models.chatbot_models.models import ChatRequest, ChatResponse, UploadResponse, HealthResponse, DeleteFileRequest,UploadRequest,ReplaceFileRequest
from genaiapp.services.chatbot_service.service import (
    file_processor,
    rag_service,
    llm_service,
    session_service,
    file_download_service,
    document_log_service,  # NEW Added
    redis_backend_service, #LAst CMD
    postgres_backend_service,  # NEW Added  #LAst CMD
)
import os
from agentic.memory.storage import redis_helpers
import secrets
from genaiapp.utils.logger import get_logger
from genaiapp.services.chatbot_service.sourcejudge import grounding_checker
logger = get_logger(__name__)

# =============================================================================
# HELPER FUNCTION - Get Relevant Memory
# =============================================================================
async def get_relevant_memory(session_id: str, query: str, limit: int = 10) -> str:
    """
    Get relevant memory using redis_helpers.search_relevant_context
    
    This replaces the duplicate search logic
    """
    if not redis_backend_service.is_ready:
        return ""
    
    try:
        logger.debug(f"Searching relevant memory for session={session_id}, query='{query}'")
        # Use redis_helpers search function directly
        relevant_context = await redis_helpers.search_relevant_context(
            session_id=session_id,
            current_query=query,
            limit=limit
        )
        logger.debug(f"Relevant memory context found: {relevant_context}")
        if relevant_context:
            return relevant_context
        
    except Exception as e:
        logger.error(f"Relevant memory search failed: {e}", exc_info=True)
        return ""

# =============================================================================
# UPLOAD CONTROLLER
# =============================================================================

class UploadController:
    """Handle file uploads"""
    
    @staticmethod
    async def upload_document(
        request: UploadRequest,
        company: Company,
        db: AsyncSession
    ) -> UploadResponse:

        """Upload and process document"""
        if not rag_service.is_ready:
            logger.warning("Upload attempted but RAG pipeline is not ready")
            raise HTTPException(503, "RAG pipeline not initialized")
        
       

        temp_file_path = None
       
        try:
            result = await db.execute(
                select(DocumentUpload).where(DocumentUpload.document_id == request.documentId)
            )
            logger.debug(f"Checking for existing document with ID: {request.documentId}")
            rows = result.scalars().all()
            logger.debug(f"Existing rows found: {rows}")

            existing = rows[0] if rows else None
            logger.debug(f"Existing record: {existing}")
            if existing:
                raise HTTPException(
                    status_code=409,
                    detail=f"DocumentId already exists with document_id={request.documentId}"
            )
            # 1. Download file from URL
            file_bytes, temp_file_path = await file_download_service.download_from_url(
                str(request.documentUrl),
                # str(os.path.join("/opt/", request.document_url)),
                request.documentName
            )
            logger.info(f"File downloaded to temp path: {temp_file_path}, size: {len(file_bytes)} bytes")
            # 2. Extract text from downloaded file
            text = await file_processor.extract_text_from_file(
                temp_file_path,
                request.documentName
            )
            logger.info(f"Text extracted, length: {len(text)} characters")

            # pages = await file_processor.extract_text_from_file(file)
            if not text or all(not page["text"].strip() for page in text):
                raise HTTPException(400, "File is empty or unreadable")
            
            # if not pages or all(not p["text"].strip() for p in pages):
            #  raise HTTPException(400, "File is empty or unreadable")
            # Ingest into RAG
            # chunk_ids = []
            for page in text:
                chunk_ids = await rag_service.ingest_text(
                    page['text'], 
                    metadata={
                    "page": str(page['page']),
                    "source": request.documentName,
                    "document_id": request.documentId,
                    "org_id": request.orgId,
                    "user_id": request.userId,
                    "user_role": request.userRole,
                    "company_name": company.client_name,
                    }
                )
              # 4. Save upload record to database
            upload_record = DocumentUpload(
                document_id=request.documentId,
                org_id=request.orgId,
                user_id=request.userId,
                user_role=request.userRole,
                document_name=request.documentName,
                document_url=str(request.documentUrl),
                status="completed",
                updated_at=datetime.utcnow(),
            )
            db.add(upload_record)
            await db.commit()
            #  Insert Log (ADD)
            await document_log_service.insert_document_log(db, request, action="ADD", old_doc=None, new_doc=upload_record)
            await db.commit()
            logger.info(f"Saving upload record to database: {upload_record}")
            # for page in pages:
            #     ids = await rag_service.ingest_text(
            #         page["text"],
            #         metadata={
            #             "source": file.filename,
            #             "page": page["page"],
            #             "session_id": session_id,
            #             "company_id": "456_company"
            #         },
            #     )
            #     chunk_ids.extend(ids)
            # Save file upload info to Redis
            #LAst CMD
            await redis_backend_service.save_file_upload(
                company_id=request.orgId,
                filename=request.documentName,
                text_size=len(text),
            )
            #LAst CMD

            # Save file upload info to PostgreSQL - NEW Added
            #LAst CMD
            await postgres_backend_service.save_file_upload(
                filename=request.documentName,
                text_size=len(text),
                company_id=request.orgId
            )
            #LAst CMD
            
            # # Update in-memory session (fallback)
            # session = session_service.get_or_create(session_id)
            # session["uploaded_files"].append({
            #     "filename": file.filename,
            #     "size": len(text),
            #     "chunks": len(chunk_ids),
            #     "uploaded_at": datetime.now().isoformat()
            # })
            
            
            return UploadResponse(
                status="success",
                message=f"Successfully uploaded {request.documentName}",
                document_id=request.documentId,
                document_name=request.documentName,
                chunk_count=len(chunk_ids),
                file_size=len(file_bytes),
            )
        except HTTPException as e:
            raise e    
        except Exception as e:
            # Save error to database
            error_record = DocumentUpload(
                document_id=request.documentId,
                org_id=request.orgId,
                user_id=request.userId,
                user_role=request.userRole,
                document_name=request.documentName,
                document_url=str(request.documentUrl),
                status="failed",
            )
            db.add(error_record)
            await db.commit()
            
            logger.error(f"Upload failed for documentId={request.documentId} orgId={request.orgId}: {e}", exc_info=True)
            raise HTTPException(500, str(e))
            
        finally:
            # Cleanup temp file
            if temp_file_path and os.path.exists(temp_file_path):
                try:
                    os.remove(temp_file_path)
                except:
                    pass


# =============================================================================
# CHAT CONTROLLER
# =============================================================================

class ChatController:
    """Handle chat messages"""
    
    @staticmethod
    async def process_message(request: ChatRequest, token_payload: dict = None,) -> ChatResponse:
        logger.debug(f"Token received in controller: {token_payload}")
        """Process chat message with Redis chat history"""
        if not rag_service.is_ready:
            logger.warning("Chat attempted but RAG pipeline is not ready")
            raise HTTPException(503, "RAG pipeline not initialized")
        
        logger.info(f"Query from userId={request.userId}, sessionId={request.sessionId}: {request.message}")
        
        try:
            # Check if documents uploaded           
            
            # Get chat history - Try PostgreSQL first, fallback to Redis new code
            chat_history = []
            #LAst CMD
          #  Try Redis first (FAST)
            if redis_backend_service.is_ready:
                chat_history = await redis_backend_service.get_chat_history(
                    request.sessionId,
                    limit=50
                )
                logger.info(f"Redis history fetched: {len(chat_history)} messages")
                logger.info("Chat history from Redis:", len(chat_history))
                print("Chat history from Redis:", chat_history)

            #  If Redis is empty, fallback to PostgreSQL (SOURCE OF TRUTH)
            if not chat_history and postgres_backend_service.is_ready:
                chat_history = await postgres_backend_service.get_chat_history(
                    request.sessionId,
                    limit=50
                )
                logger.debug(f"PostgreSQL history fetched: {len(chat_history)} messages")
                print("Chat history from PostgreSQL:", chat_history)



                #  Sync Postgres history into Redis (CACHE)
                if chat_history and redis_backend_service.is_ready:
                    logger.info("Syncing PostgreSQL history into Redis cache")
                    await redis_backend_service.sync_session_history(
                        request.sessionId,
                        chat_history
                    )
            #LAst CMD

            logger.debug(f"Final chat history used: {len(chat_history)} messages")
            logger.debug(f"Chat history: {chat_history}")
            print("Final chat history used:", chat_history)
            # LAst CMD
            # Query RAG pipeline with history-aware callback
               # 2) Search relevant memory (semantic-like keyword search)
            relevant_memory = await get_relevant_memory(
                session_id=request.sessionId,
                query=request.message,
                limit=5
            )
            logger.debug(f"Relevant memory retrieved: {relevant_memory}")
            print("Relevant memory:", relevant_memory)
            result = await rag_service.query(
                request.message, 
                # where={"org_id": "company456"},
                where={"org_id": token_payload.get("org_id")},
                #     where={
            #     "$and": [
            #         {"org_id": "456_company"},
            #         {"user_role": "admin123"}  
            #     ]
            #    },
                llm_callback=lambda context, question: llm_service.generate_answer(
                    context=context, 
                    question=question, 
                    chat_history=chat_history,
                    extra_memory=relevant_memory
                )
            )
            #LAst CMD
            logger.info(f"RAG pipeline queried for org_id={token_payload.get('org_id')}")
           

            # Extract sources
            sources = ChatController._extract_sources(result)
            logger.debug(f"Sources extracted: {sources}")
            #LAst CMD

            #Newly added grounding agent call
                # 5. AGENTIC GROUNDING CHECK
            #    Ask the LLM agent: "Did the reply actually use the docs?"
            #    Only show sources if the agent says YES.
            # ----------------------------------------------------------
            is_grounded = await grounding_checker.should_show_sources(
                question=request.message,
                assistant_reply=result.answer,
                context_chunks=sources,     # list of {source, content, ...}
                chat_history=chat_history   # ✅ ADD THIS
            )
            print(f"Grounding decision54:",is_grounded)
            # Sources shown to user only when grounded
            sources_for_response = sources if is_grounded else []

            logger.info(
                f"Grounding agent decision: {'SHOW' if is_grounded else 'HIDE'} sources "
                f"for question='{request.message[:60]}'"
            )
            # Save to Redis AFTER generating response
            await redis_backend_service.save_message(
                request.sessionId, 
                "user", 
                request.message
            )
            await redis_backend_service.save_message(
                request.sessionId, 
                "assistant", 
                result.answer, 
                sources
            )

            # Save to PostgreSQL - NEW Code
            await postgres_backend_service.save_message(
                request.sessionId, 
                "user", 
                request.message,
            )
            await postgres_backend_service.save_message(
                request.sessionId, 
                "assistant", 
                result.answer, 
                sources
            )
            #LAst CMD
            # Update in-memory session (fallback)
            session = session_service.get_or_create(request.sessionId)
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
            
            logger.info(f"Generated response with {len(sources)} sources for sessionId={request.sessionId}")
            
            return ChatResponse(
                reply=result.answer,
                # sources=sources, old code
                sources=sources_for_response,  # Only include sources if grounded
                intent="query",
                confidence=0.9,
                timestamp=datetime.now().isoformat(),
                sessionId=request.sessionId
            )
            
        except Exception as e:
            logger.error(f"Error processing query for sessionId={request.sessionId}: {e}", exc_info=True)
            raise HTTPException(500, str(e))
    
    @staticmethod
    def _extract_sources(result) -> List[dict]:
        """Extract unique sources from RAG result"""
        sources = []
        unique_sources = set()
        if hasattr(result, "context") and result.context:
            chunks = result.context.chunks
            scores = result.context.scores
            
            # Pair chunk + score correctly
            for chunk, score in list(zip(chunks, scores))[:8]:
                metadata = getattr(chunk, "metadata", {}) or {}
                source_name = metadata.get("source", "Unknown")
                page_number = metadata.get("page", "N/A")
                # Track unique sources
                # unique_sources.add(source_name)
                unique_sources.add((source_name, page_number))
                
                # Add source with details
                sources.append({
                    "source": source_name,
                    "page": page_number,  # NEW
                    "score": float(score),
                    "content": chunk.content[:1000]
                })
        
        return sources
# =============================================================================
# HEALTH CONTROLLER
# =============================================================================

class HealthController:
    """Handle health checks"""
    
    @staticmethod
    async def get_health(accessToken) -> HealthResponse:
        """Get health status including Redis"""
         #LAst CMD
        redis_healthy = await redis_backend_service.health_check()
        postgres_healthy = await postgres_backend_service.health_check()  # NEW
        #LAst CMD
        return HealthResponse(
            status="healthy" if rag_service.is_ready else "initializing",
            rag_pipeline=rag_service.is_ready,
            active_sessions=session_service.count(),
            timestamp=datetime.now().isoformat(),
            redis_backend=redis_healthy,  #LAst CMD
            postgres_backend=postgres_healthy,   #LAst CMD
            session_id = secrets.token_urlsafe(22),
            org_id = accessToken.get("org_id")
        )


# =============================================================================
# SESSION CONTROLLER
# =============================================================================

class SessionController:
    """Handle session operations"""
    
    @staticmethod
    async def get_session(session_id: str) -> dict:
        """Get session data from Redis"""
       
        #LAst CMD
        # NEW: Get session data from PostgreSQL
        if postgres_backend_service.is_ready:
            chat_history = await postgres_backend_service.get_chat_history(session_id)
            uploaded_files = await postgres_backend_service.get_uploaded_files("456_company")
        else:
            chat_history = await redis_backend_service.get_chat_history(session_id)
            uploaded_files = await redis_backend_service.get_uploaded_files(session_id)
        #LAst CMD
        
        return {
            "sessionId": session_id,
            "messageCount": len(chat_history),
            "messages": chat_history,
            "uploadedFiles": uploaded_files,
            "uploadedFilesCount": len(uploaded_files),
            "timestamp": datetime.now().isoformat()
        }
    
    @staticmethod
    async def clear_session(session_id: str) -> dict:
        """Clear session data from Redis and memory"""
        # Clear from Redis old code
        count = await redis_backend_service.clear_session(session_id)
        
        #new code
        #LAst CMD
        redis_count = await redis_backend_service.clear_session(session_id)
        
        # # Clear from PostgreSQL - NEW
        postgres_count = await postgres_backend_service.clear_session(session_id)
        #LAst CMD
        # Clear from memory
        session_service.clear(session_id)
        
        return {
            # "status": "success", 
            # "message": f"Session {session_id} cleared",
            # "entries_deleted": count
            "status": "success", 
            "message": f"Session {session_id} cleared",
            "redis_deleted": redis_count,        #LAst CMD
            "postgres_deleted": postgres_count  #LAst CMD
        }

# =============================================================================
# DELETE FILE SERVICE
# =============================================================================

class DeleteFileService:
    """Handle file deletion safely"""

    @staticmethod
    async def delete_files(request:DeleteFileRequest,company: dict, db: AsyncSession) -> dict:
        logger.info(f"Delete request for documentId={request.documentId}, orgId={request.orgId}, company={company.client_name}")
        if not rag_service.is_ready:
            raise HTTPException(503, "RAG pipeline not initialized")
        logger.debug(f"Deleting file '{request.documentId}' for company '{company.client_name}'")
        #  1) Check document exists in DB
        result = await db.execute(
            select(DocumentUpload).where(
                DocumentUpload.document_id == request.documentId,
                DocumentUpload.org_id == request.orgId
            )
        )
        existing_doc = result.scalar_one_or_none()

        
        pipeline = rag_service.pipeline
        vector_store = pipeline._vector_store

        embedding_dim = pipeline._embedding_model.dimension
        dummy_embedding = [0.0] * embedding_dim

        results = await vector_store.search(
            query_embedding=dummy_embedding,
            where={
                "$and": [
                    {"document_id": request.documentId},
                    {"org_id":request.orgId},
                    # {"user_role": request.user_role}  
                ]
            },
            limit=10_000,
        )

        logger.debug(f"Found {len(results)} vectors to delete for file '{request.documentId}'")

        if not results:
            return {
                "status": "warning",
                "message": "No matching file found"
            }

        vector_ids = [r.id for r in results]
        await vector_store.delete(vector_ids)

        #  3) Update PostgreSQL status = deleted
        existing_doc.status = "deleted"
        existing_doc.updated_at = datetime.utcnow()
        # existing_doc.deleted_at = datetime.utcnow()  # if you have this column

        await db.commit()

        #  Insert log (DELETE)
        await document_log_service.insert_document_log(db, request, action="DELETE", old_doc=existing_doc, new_doc=None)
        await db.commit()
        
        return {
            "status": "success",
            "message": f"File '{request.documentId}' deleted for company '{company.client_name}'",
            "deleted_vectors": len(vector_ids),
        }
# =============================================================================
# REPLACE DOCUMENT SERVICE
# =============================================================================
class ReplaceDocumentController:
    """Replace existing document safely (delete vectors + re-upload)"""

    @staticmethod
    async def replace_document(
        request: ReplaceFileRequest,
        company: Company,
        db: AsyncSession
    ) -> UploadResponse:

        if not rag_service.is_ready:
            logger.warning("Replace attempted but RAG pipeline is not ready")
            raise HTTPException(503, "RAG pipeline not initialized")

        temp_file_path = None
        existing_doc = None
        old_doc_snapshot = None

        try:
            # =========================================================
            # 1) Check if document exists in PostgreSQL
            # =========================================================
            result = await db.execute(
                select(DocumentUpload).where(
                    DocumentUpload.document_id == request.documentId,
                    DocumentUpload.org_id == request.orgId,
                )
            )
            existing_doc = result.scalar_one_or_none()

            deleted_result = await db.execute(
                select(DocumentUpload).where(
                    DocumentUpload.document_id == request.documentId,
                    DocumentUpload.status == "deleted"
                )
            )
            already_delete = deleted_result.scalar_one_or_none()
            if already_delete:
                raise HTTPException(
                    status_code=404,
                    detail=f"Already deleted document with id={request.documentId}"
                )
            if not existing_doc:
                raise HTTPException(
                    status_code=404,
                    detail=f"Document not found with id={request.documentId}"
                )

            logger.info(f"Document exists. Replacing: {request.documentId}")

            #  Save old snapshot for log
            old_doc_snapshot = DocumentUpload(
                document_id=existing_doc.document_id,
                org_id=existing_doc.org_id,
                user_id=existing_doc.user_id,
                user_role=existing_doc.user_role,
                document_name=existing_doc.document_name,
                document_url=existing_doc.document_url,
                status=existing_doc.status,
                updated_at=existing_doc.updated_at
            )

            # =========================================================
            # 2) Delete vectors from vector store
            # =========================================================
            pipeline = rag_service.pipeline
            vector_store = pipeline._vector_store

            embedding_dim = pipeline._embedding_model.dimension
            dummy_embedding = [0.0] * embedding_dim

            results = await vector_store.search(
                query_embedding=dummy_embedding,
                where={
                    "$and": [
                        {"document_id": request.documentId},
                        {"org_id": request.orgId},
                    ]
                },
                limit=10_000,
            )

            logger.debug(f"Found {len(results)} vectors to delete for replacement")

            if results:
                vector_ids = [r.id for r in results]
                await vector_store.delete(vector_ids)
                logger.info(f"Deleted {len(vector_ids)} vectors for documentId={request.documentId}")

            # =========================================================
            # 3) Download file
            # =========================================================
            file_bytes, temp_file_path = await file_download_service.download_from_url(
                str(request.documentUrl),
                request.documentName
            )

            # =========================================================
            # 4) Extract text
            # =========================================================
            text = await file_processor.extract_text_from_file(
                temp_file_path,
                request.documentName
            )
            # if not text.strip():
            #     logger.warning(f"Extracted text is empty for documentId={request.documentId}")
            #     raise HTTPException(400, "File is empty or unreadable")
            if not text or all(not page["text"].strip() for page in text):
                raise HTTPException(400, "File is empty or unreadable")

            # =========================================================
            # 5) Ingest into vector store
            # =========================================================
            for page in text:
                chunk_ids = await rag_service.ingest_text(
                    page['text'], 
                    metadata={
                    "page": str(page['page']),
                    "source": request.documentName,
                    "document_id": request.documentId,
                    "org_id": request.orgId,
                    "user_id": request.userId,
                    "user_role": request.userRole,
                    "company_name": company.client_name,
                    }
                )

            # =========================================================
            # 6) Update PostgreSQL record
            # =========================================================
            existing_doc.document_name = request.documentName
            existing_doc.document_url = str(request.documentUrl)
            existing_doc.user_id = request.userId
            existing_doc.user_role = request.userRole
            existing_doc.status = "Updated"
            existing_doc.updated_at = datetime.utcnow()
            await db.commit()
            # =========================================================
            # 7) Insert log (UPDATE)
            # =========================================================
            await document_log_service.insert_document_log(
                db=db,
                request=request,
                action="UPDATE",
                old_doc=old_doc_snapshot,
                new_doc=existing_doc
            )

            #  Commit only once
            await db.commit()

            return UploadResponse(
                status="success",
                message=f"Document replaced successfully: {request.documentName}",
                document_id=request.documentId,
                document_name=request.documentName,
                chunk_count=len(chunk_ids),
                file_size=len(file_bytes),
            )

        except HTTPException:
            await db.rollback()
            raise

        except Exception as e:
            await db.rollback()

            # mark failed
            if existing_doc:
                existing_doc.status = "failed_replace"
                existing_doc.updated_at = datetime.utcnow()
                await db.commit()

            raise HTTPException(500, str(e))

        finally:
            if temp_file_path and os.path.exists(temp_file_path):
                try:
                    os.remove(temp_file_path)
                except:
                    pass

# =============================================================================
# CONTROLLER INSTANCES
# =============================================================================

upload_controller = UploadController()
chat_controller = ChatController()
health_controller = HealthController()
session_controller = SessionController()
delete_file = DeleteFileService()
replace_file = ReplaceDocumentController()
