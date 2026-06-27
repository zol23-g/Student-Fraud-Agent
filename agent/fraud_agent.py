"""
agent/fraud_agent.py — Groq-powered fraud detection agent.
Analyzes Neo4j graph data and produces actionable fraud suggestions.
"""

import os
import json
import logging
from openai import OpenAI
from groq import Groq
from dotenv import load_dotenv
from agent.graph_queries import (
    get_high_risk_students,
    get_student_connections,
    get_fraud_rings,
    get_shared_identity_stats,
)
from agent.prompts import (
    SYSTEM_PROMPT,
    FRAUD_ANALYSIS_PROMPT,
    STUDENT_ANALYSIS_PROMPT,
    # NEW_STUDENT_PROMPT,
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
        max_tokens=400,
    )
    return response.choices[0].message.content


def analyze_all_fraud() -> str:
    high_risk = get_high_risk_students(limit=10)
    rings     = get_fraud_rings()

    if not high_risk:
        return "No student data found in Neo4j yet."

    # Pass 1: high-risk students only
    prompt1 = f"Top suspicious students (graph fraud scores):\n{json.dumps(high_risk, default=str)}\n\nList the top 5 most suspicious with brief reasons."
    part1 = _chat(prompt1)

    # Pass 2: fraud rings only
    prompt2 = f"Detected fraud ring communities:\n{json.dumps(rings, default=str)}\n\nDescribe the likely scheme for each ring."
    part2 = _chat(prompt2)

    return f"## Top suspicious students\n{part1}\n\n## Fraud rings\n{part2}"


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


# def analyze_new_student(student_record: dict) -> str:
#     """
#     Instant analysis when a new/updated student arrives from Kafka.
#     Uses the raw record + graph connections for immediate assessment.
#     """
#     sid         = student_record.get("id") or student_record.get("record_id")
#     connections = get_student_connections(sid) if sid else []

#     prompt = NEW_STUDENT_PROMPT.format(
#         record=json.dumps(student_record, indent=2, default=str),
#         connections=json.dumps(connections, indent=2, default=str),
#     )
#     return _chat(prompt)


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