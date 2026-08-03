from pydantic import BaseModel
from typing import List, Optional, Dict


class RiskAssessmentRequest(BaseModel):
    query: str
    top_k: int = 5


class IncidentResult(BaseModel):
    classification: str
    accident_type: str
    mine_id: str
    document_no: str
    subunit: str
    accident_dt: str
    degree_injury: str
    narrative: str
    similarity_score: float


class LLMRationale(BaseModel):
    exposure: str
    controls: str
    occurred: str
    react: str


class LLMResult(BaseModel):
    exposure: str
    controls: str
    occurred: str
    react: str
    rationale: LLMRationale


class RiskAssessmentResponse(BaseModel):
    risk_title: str
    category: str
    risk_description: str
    severity: str
    exposure: str
    controls: str
    occurred: str
    react: str


class HealthCheckResponse(BaseModel):
    status: str
    message: str
