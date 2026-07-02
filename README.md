# Student Fraud Detection — app/ restructure

## What changed

Old structure:
```
student-fraud-agent/
├── api/
│   └── main.py          (everything in one file)
├── agent/
│   ├── fraud_agent.py
│   ├── graph_queries.py
│   └── prompts.py
└── etl/
    ├── consumer.py
    ├── decrypt.py
    └── neo4j_loader.py
```

New structure:
```
student-fraud-agent/
├── app/
│   ├── __init__.py
│   ├── main.py                 ← slim entry point, just wires routers
│   ├── schemas.py               ← shared Pydantic request/response models
│   ├── dependencies.py          ← shared helpers (student_exists, etc.)
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── system.py            ← GET /health
│   │   ├── fraud.py             ← LLM-backed endpoints
│   │   └── graph.py             ← fast, LLM-free Neo4j lookups
│   ├── agent/                   ← moved from top-level agent/
│   │   ├── fraud_agent.py
│   │   ├── graph_queries.py
│   │   └── prompts.py
│   └── etl/                     ← moved from top-level etl/
│       ├── consumer.py
│       ├── decrypt.py
│       └── neo4j_loader.py
├── main.py                       ← your existing live-pipeline launcher (unchanged)
└── .env
```

`agent/` and `etl/` are now nested inside `app/` so all imports are
relative to one package. Update their internal imports:

In `app/agent/fraud_agent.py`, change:
```python
from agent.graph_queries import ...
from agent.prompts import ...
```
to:
```python
from app.agent.graph_queries import ...
from app.agent.prompts import ...
```

In `app/etl/consumer.py`, change:
```python
from etl.neo4j_loader import ...
```
to:
```python
from app.etl.neo4j_loader import ...
```

Your root-level `main.py` (the live pipeline launcher with the
Consumer / GDS-Scheduler / Agent-Scheduler threads) stays where it is,
just update its imports the same way:
```python
from app.etl.neo4j_loader import init_schema, upsert_student, run_gds, driver
from app.agent.fraud_agent import analyze_all_fraud, analyze_student
```

## Run it

```bash
uvicorn app.main:app --reload --port 8000
```

You should see:
```
INFO:     Uvicorn running on http://127.0.0.1:8000
INFO:     Application startup complete.
```

## Test it with Swagger — step by step

1. **Open the interactive docs**

   With the server running, go to:
   ```
   http://localhost:8000/docs
   ```

   You'll see three sections matching the routers: `system`, `fraud`,
   `graph-data` — each endpoint is listed with its method, path, and
   a short description pulled from the docstring.

2. **Try the fast endpoints first**

   Click on `GET /health` → click **Try it out** → click **Execute**.
   You should get a `200` response like:
   ```json
   {
     "status": "ok",
     "neo4j_connected": true,
     "timestamp": "2026-06-27T10:15:00.000000"
   }
   ```

   If `neo4j_connected` is `false`, your Neo4j container isn't running
   or `.env` has the wrong URI/credentials — fix that before testing
   anything else.

3. **Try a graph-data endpoint**

   Expand `GET /fraud/high-risk` → **Try it out** → set `limit` to `5`
   → **Execute**. This should return instantly (no LLM call) with a
   list of your highest-scored students. Copy one `id` value from the
   response — you'll use it next.

4. **Try a student-scoped endpoint**

   Expand `GET /students/{student_id}/graph` → **Try it out** → paste
   the `id` you copied into the `student_id` field → **Execute**. You
   should see that student's raw `HAS_EMAIL` / `HAS_PHONE` / etc.
   connections.

5. **Try the LLM-backed endpoint**

   Expand `GET /fraud/student/{student_id}` → **Try it out** → same
   `student_id` → **Execute**. This one takes a few seconds (it's
   calling your LLM). You'll get back a written fraud analysis in the
   `analysis` field.

6. **Test error handling**

   Try `GET /fraud/student/{student_id}` again but type a clearly
   invalid ID like `does-not-exist`. You should get a `404` with:
   ```json
   { "detail": "Student does-not-exist not found in Neo4j." }
   ```
   This confirms your error handling works, not just the happy path.

7. **Test the chat endpoint (POST with a body)**

   Expand `POST /fraud/chat` → **Try it out**. Swagger shows an
   editable JSON body — replace it with:
   ```json
   {
     "question": "Which students share the same SSN?",
     "student_id": null
   }
   ```
   → **Execute**. You'll get a free-form LLM answer grounded in your
   graph stats.

8. **Test the full landscape analysis last**

   This one is the slowest (reads high-risk students + rings + stats,
   then sends it all to the LLM). Expand `GET /fraud/analysis` →
   **Try it out** → **Execute**, and expect 5-30 seconds depending on
   your model.

9. **Test GDS refresh**

   Expand `POST /fraud/refresh-gds` → **Try it out** → **Execute**.
   No body needed. Confirms PageRank/Louvain/WCC recompute on demand
   without needing to restart anything.

## Why this structure

- **`routes/system.py`** — anything about the API's own health, separate from business logic.
- **`routes/fraud.py`** — every endpoint that calls the LLM lives together, so it's obvious which routes are slow/costly.
- **`routes/graph.py`** — every endpoint that's pure Cypher lives together, so it's obvious which routes are fast and safe to poll frequently (e.g. from a dashboard refreshing every few seconds).
- **`schemas.py`** — one place for response shapes, so Swagger's auto-generated docs stay consistent across routers instead of three slightly different `ChatResponse` definitions drifting apart.
- **`dependencies.py`** — `student_exists()` and `student_count()` were duplicated logic before; now every router imports the same implementation.

Adding a new endpoint later means: add a function to the right file in
`routes/`, decorate it with `@router.get(...)` or `@router.post(...)`,
and it's automatically picked up — no edits needed to `main.py`.