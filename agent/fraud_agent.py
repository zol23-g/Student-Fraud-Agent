"""
agent/fraud_agent.py — Groq-powered fraud detection agent.
Analyzes Neo4j graph data and produces actionable fraud suggestions.
"""

import os
import json
import logging
from groq import Groq
from dotenv import load_dotenv
from agent.graph_queries import (
    get_high_risk_students,
    get_student_connections,
    get_fraud_rings,
    get_shared_identity_stats,
    get_recent_students,
)
from agent.prompts import (
    SYSTEM_PROMPT,
    FRAUD_ANALYSIS_PROMPT,
    STUDENT_ANALYSIS_PROMPT,
    NEW_STUDENT_PROMPT,
)

load_dotenv()
log = logging.getLogger(__name__)

client = Groq(api_key=os.getenv("GROQ_API_KEY"))
MODEL  = "llama-3.3-70b-versatile"


def _chat(user_message: str, temperature: float = 0.2) -> str:
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": user_message},
        ],
        temperature=temperature,
        max_tokens=2048,
    )
    return response.choices[0].message.content


def analyze_all_fraud() -> str:
    """Full fraud landscape analysis — called on startup and on schedule."""
    high_risk    = get_high_risk_students(limit=25)
    shared_stats = get_shared_identity_stats()
    rings        = get_fraud_rings()

    if not high_risk:
        return "No student data found in Neo4j yet. Waiting for ETL to load records."

    prompt = FRAUD_ANALYSIS_PROMPT.format(
        total_students=high_risk[0].get("total", "?") if high_risk else 0,
        high_risk=json.dumps(high_risk,    indent=2, default=str),
        shared_stats=json.dumps(shared_stats, indent=2, default=str),
        rings=json.dumps(rings,         indent=2, default=str),
    )
    return _chat(prompt)


def analyze_student(student_id) -> str:
    """Deep fraud analysis for a specific student."""
    connections = get_student_connections(student_id)
    if not connections:
        return f"Student {student_id} not found in Neo4j."

    prompt = STUDENT_ANALYSIS_PROMPT.format(
        student_data=json.dumps(connections[0], indent=2, default=str),
        connections=json.dumps(connections,      indent=2, default=str),
    )
    return _chat(prompt)


def analyze_new_student(student_record: dict) -> str:
    """
    Instant analysis when a new/updated student arrives from Kafka.
    Uses the raw record + graph connections for immediate assessment.
    """
    sid         = student_record.get("id") or student_record.get("record_id")
    connections = get_student_connections(sid) if sid else []

    prompt = NEW_STUDENT_PROMPT.format(
        record=json.dumps(student_record, indent=2, default=str),
        connections=json.dumps(connections, indent=2, default=str),
    )
    return _chat(prompt)


def chat_with_agent(question: str, student_id=None) -> str:
    """Free-form conversation — used by CLI."""
    context = ""
    if student_id:
        conns   = get_student_connections(student_id)
        context = f"\n\nContext — student {student_id} graph data:\n{json.dumps(conns, indent=2, default=str)}"
    return _chat(question + context, temperature=0.4)


# ── Interactive CLI ───────────────────────────────────────────
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print("\n╔══════════════════════════════════════════╗")
    print("║  Student Fraud Detection Agent (CLI)    ║")
    print("╠══════════════════════════════════════════╣")
    print("║  Commands:                              ║")
    print("║    all          — full landscape scan   ║")
    print("║    student <id> — analyze one student   ║")
    print("║    rings        — show fraud rings      ║")
    print("║    stats        — shared identity stats ║")
    print("║    <question>   — ask anything          ║")
    print("╚══════════════════════════════════════════╝\n")

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nBye.")
            break

        if not user_input:
            continue

        if user_input.lower() == "all":
            print("\nAnalyzing full fraud landscape...\n")
            print(analyze_all_fraud())

        elif user_input.lower().startswith("student "):
            parts = user_input.split()
            if len(parts) < 2:
                print("Usage: student <id>")
                continue
            print(f"\nAnalyzing student {parts[1]}...\n")
            print(analyze_student(parts[1]))

        elif user_input.lower() == "rings":
            rings = get_fraud_rings()
            print(json.dumps(rings, indent=2, default=str))

        elif user_input.lower() == "stats":
            stats = get_shared_identity_stats()
            print(json.dumps(stats, indent=2, default=str))

        else:
            print("\n" + chat_with_agent(user_input) + "\n")