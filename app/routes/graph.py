"""
app/routes/graph.py — Raw graph data endpoints (no LLM calls).

These are fast (milliseconds) since they only run Cypher queries.
Use these for dashboards or anything that needs frequent refreshing
without burning LLM tokens on every request.
"""

from fastapi import APIRouter, HTTPException, Query

from app.dependencies import student_exists
from app.agent.graph_queries import (
    get_high_risk_students,
    get_student_connections,
    get_fraud_rings,
    get_shared_identity_stats,
)

router = APIRouter(prefix="", tags=["graph-data"])


@router.get("/fraud/high-risk")
def high_risk(limit: int = Query(10, ge=1, le=100)):
    """Top N highest fraud-score students, straight from Neo4j."""
    return {"students": get_high_risk_students(limit=limit), "limit": limit}


@router.get("/fraud/rings")
def fraud_rings():
    """Detected fraud ring communities (Louvain), straight from Neo4j."""
    return {"rings": get_fraud_rings()}


@router.get("/fraud/stats")
def shared_stats():
    """Shared-identity statistics (email/phone/ssn/ip collisions)."""
    return {"stats": get_shared_identity_stats()}


@router.get("/students/{student_id}/graph")
def student_graph(student_id: str):
    """Raw graph connections for one student — no LLM, just Cypher results."""
    if not student_exists(student_id):
        raise HTTPException(status_code=404, detail=f"Student {student_id} not found.")
    connections = get_student_connections(student_id)
    return {"student_id": student_id, "connections": connections}