
import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routes import system, fraud, graph

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

app = FastAPI(
    title="Student Fraud Detection API",
    description=(
        "On-demand fraud analysis powered by Neo4j Graph Data Science "
        "and an LLM agent.\n\n"
        "- **system** — health checks\n"
        "- **fraud** — LLM-backed analysis (slower, costs tokens)\n"
        "- **graph-data** — raw Neo4j lookups (fast, no LLM)\n"
    ),
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(system.router)
app.include_router(fraud.router)
app.include_router(graph.router)