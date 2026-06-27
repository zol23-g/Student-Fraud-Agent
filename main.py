"""
main.py — Start everything:
  1. ETL consumer (background thread) — streams MySQL → Neo4j via Kafka
  2. GDS scheduler (background thread) — re-runs graph algorithms every N minutes
  3. Fraud agent (foreground) — auto-analyzes on startup + reacts to new records
"""

import threading
import time
import logging
import os
import sys
import signal
from datetime import datetime
from dotenv import load_dotenv
from fastapi import FastAPI

load_dotenv()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(threadName)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler("fraud_agent.log", encoding="utf-8")
    ]
)
log = logging.getLogger(__name__)

# FastAPI app exposed for uvicorn
app = FastAPI(title="Student Fraud Detection API")

# ── Shared state ──────────────────────────────────────────────
state = {
    "records_loaded":    0,
    "last_gds_run":      None,
    "last_analysis":     None,
    "running":           True,
    "initial_load_done": False,
}

GDS_INTERVAL_MINUTES  = 10   # re-run GDS every 10 min
AGENT_INTERVAL_MINUTES = 5   # re-run fraud analysis every 5 min
INITIAL_GDS_AFTER      = 30  # wait N records before first GDS run

# ── Thread 1: ETL Consumer ────────────────────────────────────
def run_consumer():
    import json
    from kafka import KafkaConsumer
    from app.etl.neo4j_loader import upsert_student, run_gds

    TOPIC  = os.getenv("KAFKA_TOPIC",  "safe.safe.students")
    BROKER = os.getenv("KAFKA_BROKER", "127.0.0.1:9092")

    log.info(f"[Consumer] Connecting to {BROKER} → {TOPIC}")

    while state["running"]:
        try:
            consumer = KafkaConsumer(
                TOPIC,
                bootstrap_servers=[BROKER],
                group_id="student-fraud-etl",
                auto_offset_reset="earliest",
                value_deserializer=lambda m: json.loads(
                    m.decode("utf-8", errors="replace")
                ),
                request_timeout_ms=30000,
                session_timeout_ms=25000,
                heartbeat_interval_ms=8000,
                max_poll_interval_ms=300000,
            )

            log.info("[Consumer] Kafka connected — streaming records into Neo4j...")

            for msg in consumer:
                if not state["running"]:
                    break
                try:
                    raw     = msg.value
                    payload = raw.get("payload", raw)
                    op      = payload.get("op", "r")

                    if op == "d":
                        continue

                    after = payload.get("after")
                    if not after:
                        continue

                    upsert_student(after)
                    state["records_loaded"] += 1
                    n = state["records_loaded"]

                    log.info(
                        f"[Consumer] [{n}] id={after.get('id')} "
                        f"name={after.get('full_name') or after.get('last_name')} "
                        f"fraud_rating={after.get('fraud_rating')} "
                        f"ring={after.get('fraud_ring_flag')}"
                    )

                    # First GDS run after enough records are loaded
                    if n == INITIAL_GDS_AFTER and not state["initial_load_done"]:
                        log.info("[Consumer] Initial batch loaded — triggering GDS...")
                        threading.Thread(
                            target=_run_gds_and_analyze,
                            name="GDS-Initial",
                            daemon=True
                        ).start()

                    # Trigger agent on every new INSERT or UPDATE (op c or u)
                    elif op in ("c", "u") and state["initial_load_done"]:
                        sid = after.get("id")
                        log.info(f"[Consumer] New/updated student {sid} — triggering analysis...")
                        threading.Thread(
                            target=_analyze_single,
                            args=(sid,),
                            name=f"Agent-{sid}",
                            daemon=True
                        ).start()

                except Exception as e:
                    log.error(f"[Consumer] Message error: {e}", exc_info=True)

        except Exception as e:
            log.error(f"[Consumer] Connection error: {e} — retrying in 10s...")
            time.sleep(10)


# ── Thread 2: GDS Scheduler ───────────────────────────────────
def run_gds_scheduler():
    from app.etl.neo4j_loader import run_gds

    log.info(f"[GDS] Scheduler started — runs every {GDS_INTERVAL_MINUTES} min")

    # Wait for initial load first
    while state["running"] and not state["initial_load_done"]:
        time.sleep(5)

    while state["running"]:
        time.sleep(GDS_INTERVAL_MINUTES * 60)
        if state["running"] and state["records_loaded"] > 0:
            log.info("[GDS] Scheduled run starting...")
            _run_gds_and_analyze()


# ── Thread 3: Agent Scheduler ─────────────────────────────────
def run_agent_scheduler():
    log.info(f"[Agent] Scheduler started — runs every {AGENT_INTERVAL_MINUTES} min")

    # Wait for initial analysis
    while state["running"] and not state["initial_load_done"]:
        time.sleep(5)

    while state["running"]:
        time.sleep(AGENT_INTERVAL_MINUTES * 60)
        if state["running"] and state["initial_load_done"]:
            log.info("[Agent] Scheduled fraud analysis...")
            _run_full_analysis()


# ── Helpers ───────────────────────────────────────────────────
def _run_gds_and_analyze():
    from app.etl.neo4j_loader import run_gds
    from app.agent.fraud_agent import analyze_all_fraud

    try:
        log.info("[GDS] Running graph algorithms (PageRank, Louvain, WCC)...")
        run_gds()
        state["last_gds_run"]      = datetime.now()
        state["initial_load_done"] = True
        log.info("[GDS] Complete — triggering full fraud analysis...")
        _run_full_analysis()
    except Exception as e:
        log.error(f"[GDS] Error: {e}", exc_info=True)


def _run_full_analysis():
    from app.agent.fraud_agent import analyze_all_fraud

    try:
        log.info("[Agent] Running full fraud landscape analysis...")
        result = analyze_all_fraud()
        state["last_analysis"] = datetime.now()
        _print_analysis("FULL FRAUD LANDSCAPE ANALYSIS", result)
    except Exception as e:
        log.error(f"[Agent] Analysis error: {e}", exc_info=True)


def _analyze_single(student_id):
    from app.agent.fraud_agent import analyze_student

    try:
        log.info(f"[Agent] Analyzing student {student_id}...")
        result = analyze_student(student_id)
        _print_analysis(f"STUDENT {student_id} FRAUD ANALYSIS", result)
    except Exception as e:
        log.error(f"[Agent] Student analysis error: {e}", exc_info=True)


def _print_analysis(title: str, content: str):
    border = "═" * 60
    ts     = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"\n{border}")
    print(f"  {title}")
    print(f"  {ts}")
    print(f"{border}")
    print(content)
    print(f"{border}\n")
    sys.stdout.flush()

    # Also append to log file
    with open("fraud_alerts.log", "a", encoding="utf-8") as f:
        f.write(f"\n{border}\n{title}\n{ts}\n{border}\n{content}\n{border}\n")


# ── Graceful shutdown ─────────────────────────────────────────
def _shutdown(sig, frame):
    log.info("Shutting down...")
    state["running"] = False
    sys.exit(0)

signal.signal(signal.SIGINT,  _shutdown)
signal.signal(signal.SIGTERM, _shutdown)


# ----- FastAPI startup / shutdown events -----
def start_services():
    """Start initialization and background threads (same behavior as __main__)."""
    from app.etl.neo4j_loader import init_schema, driver

    print("\n" + "═" * 60)
    print("  Student Fraud Detection System")
    print("  Starting all services...")
    print("═" * 60 + "\n")

    # Initialize Neo4j schema
    log.info("[Init] Setting up Neo4j schema...")
    init_schema()

    # Check if data already exists in Neo4j → run analysis immediately
    with driver.session() as s:
        result = s.run("MATCH (s:Student) RETURN count(s) AS cnt").single()
        existing = result["cnt"] if result else 0

    if existing > 0:
        log.info(f"[Init] Found {existing} existing students in Neo4j")
        log.info("[Init] Running GDS + initial analysis on existing data...")
        state["records_loaded"]    = existing
        state["initial_load_done"] = False
        # Run immediately in background so consumer can start
        threading.Thread(
            target=_run_gds_and_analyze,
            name="GDS-Startup",
            daemon=True
        ).start()
    else:
        log.info("[Init] No existing data — will analyze after first batch loads")

    # Start background threads
    threads = [
        threading.Thread(target=run_consumer,       name="Consumer",      daemon=True),
        threading.Thread(target=run_gds_scheduler,  name="GDS-Scheduler", daemon=True),
        threading.Thread(target=run_agent_scheduler, name="Agent-Scheduler", daemon=True),
    ]
    for t in threads:
        t.start()
        log.info(f"[Init] Started thread: {t.name}")

    print("\n✓ All services running. Press Ctrl+C to stop.\n")
    print("  Logs:         fraud_agent.log")
    print("  Fraud alerts: fraud_alerts.log\n")

    # Keep main thread alive while services run
    while state["running"]:
        time.sleep(1)


@app.on_event("startup")
async def _fastapi_startup():
    # Start services in a background thread to avoid blocking the event loop
    threading.Thread(target=start_services, name="StartServices", daemon=True).start()


@app.on_event("shutdown")
async def _fastapi_shutdown():
    log.info("API shutdown — stopping services...")
    state["running"] = False


@app.get("/")
def _root():
    return {
        "status": "running" if state["running"] else "stopped",
        "records_loaded": state["records_loaded"],
        "last_analysis": state["last_analysis"].isoformat() if state["last_analysis"] else None,
    }


# ── Entry point ───────────────────────────────────────────────
if __name__ == "__main__":
    from app.etl.neo4j_loader import init_schema

    print("\n" + "═" * 60)
    print("  Student Fraud Detection System")
    print("  Starting all services...")
    print("═" * 60 + "\n")

    # Initialize Neo4j schema
    log.info("[Init] Setting up Neo4j schema...")
    init_schema()

    # Check if data already exists in Neo4j → run analysis immediately
    from app.etl.neo4j_loader import driver
    with driver.session() as s:
        result = s.run("MATCH (s:Student) RETURN count(s) AS cnt").single()
        existing = result["cnt"] if result else 0

    if existing > 0:
        log.info(f"[Init] Found {existing} existing students in Neo4j")
        log.info("[Init] Running GDS + initial analysis on existing data...")
        state["records_loaded"]    = existing
        state["initial_load_done"] = False
        # Run immediately in background so consumer can start
        threading.Thread(
            target=_run_gds_and_analyze,
            name="GDS-Startup",
            daemon=True
        ).start()
    else:
        log.info("[Init] No existing data — will analyze after first batch loads")

    # Start background threads
    threads = [
        threading.Thread(target=run_consumer,       name="Consumer",      daemon=True),
        threading.Thread(target=run_gds_scheduler,  name="GDS-Scheduler", daemon=True),
        threading.Thread(target=run_agent_scheduler, name="Agent-Scheduler", daemon=True),
    ]
    for t in threads:
        t.start()
        log.info(f"[Init] Started thread: {t.name}")

    print("\n✓ All services running. Press Ctrl+C to stop.\n")
    print("  Logs:         fraud_agent.log")
    print("  Fraud alerts: fraud_alerts.log\n")

    # Keep main thread alive
    while state["running"]:
        time.sleep(1)