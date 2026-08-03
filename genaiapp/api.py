"""
API Routes (View Layer)
All endpoints - just routing, no business logic
"""

from fastapi import APIRouter, File, UploadFile, Form,Depends
from huggingface_hub import delete_file
from sqlalchemy.ext.asyncio import AsyncSession
from genaiapp.core.auth import verify_secret_key
from genaiapp.core.auth_jwt import verify_and_decode_jwt
from genaiapp.database.db import get_db
from genaiapp.database.models import Company
from genaiapp.models.chatbot_models.models import (
    ChatRequest,
    ChatResponse,
    UploadRequest,
    HealthResponse,
    UploadResponse,
    DeleteFileRequest,
    ReplaceFileRequest
)
from genaiapp.controllers.chatbot_controller.controller import (
    upload_controller,
    chat_controller,
    health_controller,
    session_controller,
    delete_file,
    replace_file
)   
from genaiapp.utils.logger import get_logger
# Risk Ai service
from fastapi import FastAPI, HTTPException, File, UploadFile
from fastapi.responses import JSONResponse
import os
import shutil
from typing import List
from genaiapp.models.risk_models.riskModels import (
    RiskAssessmentRequest,
    RiskAssessmentResponse,
    IncidentResult,
    LLMRationale,
    HealthCheckResponse,)

from genaiapp.services.risk_form_service.riskService import (
    search_incidents,
    map_severity,
    autofill_with_llm,
    calculate_risk_score,
    check_service_health,
    format_field_with_label,
    get_severity_label,
    SEVERITY_LABELS,
)
# Risk end
#Ai-suggested-Risk
from typing import Dict, Any, List, Optional
import pandas as pd


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CSV_PATH = os.path.join(SCRIPT_DIR, "output.csv")
#Ai-suggested-Risk
logger = get_logger(__name__)

router = APIRouter()

# =============================================================================
# HEALTH ENDPOINTS
# =============================================================================
@router.get("/health", response_model=HealthResponse)
async def health(
    accessToken: dict = Depends(verify_and_decode_jwt),
):
    """Detailed health check"""
    return await health_controller.get_health(accessToken)

# =============================================================================
# UPLOAD ENDPOINTS
# =============================================================================
@router.post("/api/repository/document", response_model=UploadResponse)
async def upload_document(
    request: UploadRequest,
    company: Company = Depends(verify_secret_key),
    db: AsyncSession = Depends(get_db),
): 
    """
    Upload document from URL with secret key authentication
    
    Headers:
    - X-Secret-Key: Your company secret key
    - X-Org-ID: Your organization ID
    
    Body:
    {
        "user_id": "user123",
        "user_role": "admin",
        "org_id": "company456",
        "document_id": "doc789",
        "document_url": "https://example.com/file.pdf",
        "document_name": "document.pdf"
    }
    """
    logger.info(f"Upload request received for documentId={request.documentId}, orgId={request.orgId}")
    return await upload_controller.upload_document(request, company, db)

# =============================================================================
# CHAT ENDPOINTS
# =============================================================================
@router.post("/api/chat", response_model=ChatResponse)
async def chat(
    request: ChatRequest,
    accessToken: dict = Depends(verify_and_decode_jwt),
):
    logger.info(f"Chat request received for userId={request.userId}, sessionId={request.sessionId}")
    logger.debug(f"Token payload in API layer: {accessToken}")
    return await chat_controller.process_message(request, accessToken)

# =============================================================================
# SESSION ENDPOINTS
# =============================================================================

@router.get("/api/session/{session_id}")
async def get_session(session_id: str):
    """Get session data"""
    return await session_controller.get_session(session_id)


@router.delete("/api/session/{session_id}")
async def clear_session(session_id: str):
    """Clear session data"""
    return await session_controller.clear_session(session_id)

# =============================================================================
# FEEDBACK ENDPOINT
# =============================================================================

@router.post("/api/feedback")
async def feedback(data: dict):
    """Receive user feedback"""
    print(f" Feedback: {data}")
    return {"status": "success", "message": "Feedback received"}

# =============================================================================
# DELETE FILE ENDPOINT
# =============================================================================
@router.delete("/api/repository/document")
async def delete_files(
    request: DeleteFileRequest,
    company: Company = Depends(verify_secret_key),
    db: AsyncSession = Depends(get_db)
):
    logger.info(f"Delete request received for documentId={request.documentId}, orgId={request.orgId}")
    """Delete file and associated chunks"""
    return await delete_file.delete_files(request,company,db)

# =============================================================================
# REPLACE FILE ENDPOINT
# =============================================================================
@router.put("/api/repository/document")
async def replace_files(
    request: ReplaceFileRequest,
    company: Company = Depends(verify_secret_key),
    db: AsyncSession = Depends(get_db)
):
    logger.info(f"Replace request received for documentId={request.documentId}, orgId={request.orgId}")
    """Delete file and associated chunks"""
    return await replace_file.replace_document(request,company,db)



# //Risk Ai start
@router.get("/api/riskhealth", response_model=HealthCheckResponse)
async def health_check():
    """Check if service is healthy and ready."""
    health = check_service_health()
    if health["status"] != "healthy":
        raise HTTPException(status_code=503, detail=health["message"])
    return HealthCheckResponse(**health)


# ==========================================================
# RISK ASSESSMENT ENDPOINT
# ==========================================================

@router.post("/api/risk", response_model=RiskAssessmentResponse)
async def assess_risk(request: RiskAssessmentRequest,accessToken: dict = Depends(verify_and_decode_jwt)):
    """
    Assess risk based on a hazard description.
    
    - **query**: Description of the hazard or activity (e.g., "conveyor belt", "slip on ice")
    - **top_k**: Number of similar incidents to retrieve (default: 5)
    """
    try:
        if not request.query or not request.query.strip():
            raise HTTPException(status_code=400, detail="Query cannot be empty")

        # Search similar incidents
        print(f"\n🔍 Searching for incidents related to: '{request.query}'…")
        incidents = search_incidents(request.query, request.top_k)

        # Convert incidents to response format
        matched_incidents = []
        for _, row in incidents.iterrows():
            matched_incidents.append(
                IncidentResult(
                    classification=row["CLASSIFICATION"],
                    accident_type=row["ACCIDENT_TYPE"],
                    mine_id=row["MINE_ID"],
                    document_no=row["DOCUMENT_NO"],
                    subunit=row["SUBUNIT"],
                    accident_dt=row["ACCIDENT_DT"],
                    degree_injury=row["DEGREE_INJURY"],
                    narrative=row["NARRATIVE"],
                    similarity_score=float(row["_score"]),
                )
            )

        # Map severity from worst injury
        severities = [map_severity(d) for d in incidents["DEGREE_INJURY"]]
        severity = max(severities)

        # Call LLM for autofill
        print("\n🤖 Calling GPT-4.1-mini to analyze incidents…")
        llm_result = autofill_with_llm(request.query,incidents)
        print(f"LLM Result: {llm_result}\n")
        
        # Calculate risk score
        risk_score, risk_label = calculate_risk_score(severity, llm_result)
        # Category add new code

        # Get category from incidents
        # category = get_category_from_incidents(incidents)
        # Category add new code

        # Format each field with its label description
        return RiskAssessmentResponse(
            risk_title=llm_result["risk_title"],
            category=llm_result["category"],
            risk_description=llm_result["risk_description"],
            severity=get_severity_label(severity),
            exposure=format_field_with_label('exposure', llm_result["exposure"]),
            controls=format_field_with_label('controls', llm_result["controls"]),
            occurred=format_field_with_label('occurred', llm_result["occurred"]),
            react=format_field_with_label('react', llm_result["react"]),
        )

    except HTTPException:
        raise
    except Exception as e:
        print(f"\n❌ Error during assessment: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Assessment failed: {str(e)}")

# ==========================================================
# ROOT ENDPOINT
# ==========================================================

@router.get("/api/riskcheck")
async def root():
    """API information and available endpoints."""
    return {
        "name": "Mining Risk Assessment API",
        "version": "1.0.0",
        "endpoints": {
            "GET /": "This help message",
            "GET /health": "Health check",
            "POST /assess": "Assess risk based on hazard description",
            "POST /upload-csv": "Upload CSV data file",
            "POST /upload-embeddings": "Upload embeddings file",
            "GET /docs": "Interactive API documentation (Swagger UI)",
            "GET /redoc": "ReDoc documentation",
        }
    }
