"""
app/dependencies.py — Shared helper functions used across routers.
Keeps Neo4j existence/count checks in one place instead of duplicating
them inside every route file.
"""

from app.etl.neo4j_loader import driver
 
 
def coerce_id(student_id):
    """
    Try to convert to int (matches Neo4j's stored type). Falls back
    to the original value if it's genuinely non-numeric, so this
    stays safe if you ever have string-based IDs in another node type.
    """
    try:
        return int(student_id)
    except (TypeError, ValueError):
        return student_id
 
 
def student_exists(student_id) -> bool:
    sid = coerce_id(student_id)
    with driver.session() as s:
        result = s.run(
            "MATCH (s:Student {id: $id}) RETURN count(s) AS c", id=sid
        ).single()
        return result["c"] > 0
 
 
def student_count() -> int:
    with driver.session() as s:
        result = s.run("MATCH (s:Student) RETURN count(s) AS c").single()
        return result["c"]
 
 
def neo4j_is_reachable() -> bool:
    try:
        with driver.session() as s:
            s.run("RETURN 1").single()
        return True
    except Exception:
        return False