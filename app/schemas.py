"""
app/schemas.py — Shared Pydantic request/response models.
Keeping these in one place means every router imports from here
instead of redefining the same shapes.
"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


# ── Requests ──────────────────────────────────────────────────
class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, examples=["Which students share the same address?"])
    student_id: Optional[str] = Field(None, examples=["1"])


# ── Responses ─────────────────────────────────────────────────
class HealthResponse(BaseModel):
    status: str
    neo4j_connected: bool
    timestamp: str


class ChatResponse(BaseModel):
    response: str
    elapsed_ms: int


class StudentAnalysisResponse(BaseModel):
    student_id: str
    found: bool
    analysis: str
    elapsed_ms: int


class FullAnalysisResponse(BaseModel):
    analysis: str
    student_count: int
    generated_at: str
    elapsed_ms: int


class GdsRefreshResponse(BaseModel):
    status: str
    elapsed_ms: int


class ErrorResponse(BaseModel):
    detail: str