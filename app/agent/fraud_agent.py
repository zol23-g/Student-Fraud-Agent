"""
app/agent/fraud_agent.py — Groq-powered fraud detection agent.
Analyzes Neo4j graph data and produces actionable fraud suggestions.
"""

import os
import json
import logging
from groq import Groq
from dotenv import load_dotenv
from app.agent.graph_queries import (
    get_high_risk_students,
    get_student_connections,
    get_fraud_rings,
    get_shared_identity_stats,
)
from app.agent.prompts import (
    SYSTEM_PROMPT,
    FRAUD_ANALYSIS_PROMPT,
    STUDENT_ANALYSIS_PROMPT,
)
from app.dependencies import coerce_id

load_dotenv()
log = logging.getLogger(__name__)

client = Groq(api_key=os.getenv("GROQ_API_KEY"))
MODEL = "llama-3.3-70b-versatile"


def _chat(user_message: str, temperature: float = 0.2) -> str:
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ],
        temperature=temperature,
        max_tokens=2048,
    )
    return response.choices[0].message.content


def analyze_all_fraud() -> str:
    """Full fraud landscape analysis — called on startup and on schedule."""
    high_risk = get_high_risk_students(limit=25)
    shared_stats = get_shared_identity_stats()
    rings = get_fraud_rings()

    if not high_risk:
        return "No student data found in Neo4j yet. Waiting for ETL to load records."

    prompt = FRAUD_ANALYSIS_PROMPT.format(
        high_risk=json.dumps(high_risk, indent=2, default=str),
        shared_stats=json.dumps(shared_stats, indent=2, default=str),
        rings=json.dumps(rings, indent=2, default=str),
    )
    return _chat(prompt)


def analyze_student(student_id) -> str:
    """
    Deep fraud analysis for a specific student.
    student_id may arrive as a str (e.g. from a FastAPI path param) or
    an int — coerce_id() normalizes it to match Neo4j's stored type
    before it's used in any Cypher lookup.
    """
    sid = coerce_id(student_id)
    connections = get_student_connections(sid)
    if not connections:
        return f"Student {sid} not found in Neo4j."

    prompt = STUDENT_ANALYSIS_PROMPT.format(
        student_data=json.dumps(connections[0], indent=2, default=str),
        connections=json.dumps(connections, indent=2, default=str),
    )
    return _chat(prompt)


def chat_with_agent(question: str, student_id=None) -> str:
    """Free-form conversation — used by CLI and /fraud/chat."""
    context = ""
    if student_id is not None:
        sid = coerce_id(student_id)
        conns = get_student_connections(sid)
        context = f"\n\nContext — student {sid} graph data:\n{json.dumps(conns, indent=2, default=str)}"
    return _chat(question + context, temperature=0.4)