"""
app/routes/system.py — Health and system-level endpoints.
"""

from datetime import datetime
from fastapi import APIRouter

from app.schemas import HealthResponse
from app.dependencies import neo4j_is_reachable

router = APIRouter(prefix="", tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health():
    """Liveness check — confirms the API is up and Neo4j is reachable."""
    neo4j_ok = neo4j_is_reachable()
    return HealthResponse(
        status="ok" if neo4j_ok else "degraded",
        neo4j_connected=neo4j_ok,
        timestamp=datetime.now().isoformat(),
    )