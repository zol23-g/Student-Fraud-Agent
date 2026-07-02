"""
app/routes/fraud.py — LLM-backed fraud analysis endpoints.

These endpoints call the AI agent and are slower (seconds, not
milliseconds) since they involve a model round-trip. For fast,
LLM-free graph lookups, see app/routes/graph.py instead.
"""

import time
import logging
from datetime import datetime

from fastapi import APIRouter, HTTPException

from app.schemas import (
    ChatRequest,
    ChatResponse,
    StudentAnalysisResponse,
    FullAnalysisResponse,
    GdsRefreshResponse,
    ErrorResponse,
)
from app.dependencies import student_exists, student_count
from app.agent.fraud_agent import analyze_all_fraud, analyze_student, chat_with_agent
from app.etl.neo4j_loader import run_gds

log = logging.getLogger(__name__)

router = APIRouter(prefix="/fraud", tags=["fraud"])


@router.get(
    "/analysis",
    response_model=FullAnalysisResponse,
    responses={503: {"model": ErrorResponse}},
)
def full_analysis():
    """
    Run a full fraud landscape analysis across all students.
    Pulls high-risk students, fraud rings, and shared-identity stats,
    then asks the LLM agent to summarize and recommend actions.
    """
    start = time.time()
    count = student_count()

    if count == 0:
        raise HTTPException(
            status_code=503,
            detail="No student data in Neo4j yet. Run the ETL consumer first.",
        )

    try:
        result = analyze_all_fraud()
    except Exception as e:
        log.error(f"Full analysis failed: {e}", exc_info=True)
        raise HTTPException(status_code=502, detail=f"Agent error: {e}")

    elapsed = int((time.time() - start) * 1000)
    return FullAnalysisResponse(
        analysis=result,
        student_count=count,
        generated_at=datetime.now().isoformat(),
        elapsed_ms=elapsed,
    )


@router.get(
    "/student/{student_id}",
    response_model=StudentAnalysisResponse,
    responses={404: {"model": ErrorResponse}},
)
def student_analysis(student_id: str):
    """
    Run a deep fraud analysis for one student.
    Looks at shared email/phone/SSN/IP/address connections and graph score.
    """
    start = time.time()

    if not student_exists(student_id):
        raise HTTPException(
            status_code=404, detail=f"Student {student_id} not found in Neo4j."
        )

    try:
        result = analyze_student(student_id)
    except Exception as e:
        log.error(f"Student {student_id} analysis failed: {e}", exc_info=True)
        raise HTTPException(status_code=502, detail=f"Agent error: {e}")

    elapsed = int((time.time() - start) * 1000)
    return StudentAnalysisResponse(
        student_id=student_id,
        found=True,
        analysis=result,
        elapsed_ms=elapsed,
    )


@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest):
    """Ask the fraud agent anything, optionally scoped to one student's graph context."""
    start = time.time()

    if req.student_id is not None and not student_exists(req.student_id):
        raise HTTPException(
            status_code=404, detail=f"Student {req.student_id} not found."
        )

    try:
        result = chat_with_agent(req.question, req.student_id)
    except Exception as e:
        log.error(f"Chat failed: {e}", exc_info=True)
        raise HTTPException(status_code=502, detail=f"Agent error: {e}")

    elapsed = int((time.time() - start) * 1000)
    return ChatResponse(response=result, elapsed_ms=elapsed)


@router.post("/refresh-gds", response_model=GdsRefreshResponse)
def refresh_gds():
    """
    Manually re-run GDS algorithms (PageRank, Louvain, WCC, composite score).
    Use this after bulk data changes, before calling /fraud/analysis.
    """
    start = time.time()
    try:
        run_gds()
    except Exception as e:
        log.error(f"GDS refresh failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"GDS error: {e}")

    elapsed = int((time.time() - start) * 1000)
    return GdsRefreshResponse(status="complete", elapsed_ms=elapsed)