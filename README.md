$readme = @"
# Incident Management System (IMS)

A mission-critical, high-throughput Incident Management System built for monitoring distributed infrastructure stacks including APIs, MCP Hosts, Distributed Caches, Async Queues, RDBMS, and NoSQL stores.

## Architecture Diagram

\`\`\`
                        ┌─────────────────────────────────┐
                        │         React Dashboard          │
                        │      localhost:3000              │
                        └────────────┬────────────────────┘
                                     │ HTTP
                        ┌────────────▼────────────────────┐
                        │     FastAPI Backend              │
                        │     localhost:8000               │
                        │                                  │
                        │  Rate Limiter (Token Bucket)     │
                        │  10,000/sec global               │
                        │  1,000/sec per IP                │
                        └────────────┬────────────────────┘
                                     │
                        ┌────────────▼────────────────────┐
                        │     asyncio.Queue (50,000)       │
                        │     In-Memory Backpressure       │
                        └────────────┬────────────────────┘
                                     │
                        ┌────────────▼────────────────────┐
                        │     5 Async Workers              │
                        │     Exponential Backoff Retry    │
                        └──┬─────────┬────────────────────┘
                           │         │
          ┌────────────────▼─┐   ┌───▼──────────────────┐
          │  Redis SETNX Lock │   │   MongoDB            │
          │  Atomic Debounce  │   │   Data Lake          │
          │  10s TTL          │   │   Raw Signal Audit   │
          └────────────────┬──┘   └──────────────────────┘
                           │
          ┌────────────────▼──────────────────────────────┐
          │         PostgreSQL / TimescaleDB               │
          │         Source of Truth                        │
          │         Work Items + RCA (Transactional)       │
          └───────────────────────────────────────────────┘
                           │
          ┌────────────────▼──────────────────────────────┐
          │         Redis Cache                            │
          │         Dashboard Hot-Path (5s TTL)            │
          └───────────────────────────────────────────────┘
\`\`\`

## Tech Stack

| Layer | Technology | Purpose |
|-------|-----------|---------|
| API | FastAPI + uvicorn | Async HTTP ingestion |
| Queue | asyncio.Queue | In-memory backpressure buffer |
| Source of Truth | PostgreSQL (TimescaleDB) | Work Items + RCA (transactional) |
| Data Lake | MongoDB | Raw signal audit log |
| Cache | Redis | Dashboard hot-path + debounce state |
| Frontend | React | Incident dashboard |
| Container | Docker Compose | Single-command setup |

## Setup Instructions

### Prerequisites
- Docker Desktop installed and running

### Run the Application

\`\`\`bash
git clone https://github.com/ADITYAPAREKAR/ims-project.git
cd ims-project
docker compose up --build
\`\`\`

Services will be available at:
- **Frontend Dashboard**: http://localhost:3000
- **Backend API**: http://localhost:8000
- **API Docs (Swagger)**: http://localhost:8000/docs
- **Health Check**: http://localhost:8000/health

### Run Tests

\`\`\`bash
docker exec ims_backend pytest tests/ -v
\`\`\`

### Run Simulation Script

\`\`\`bash
pip install requests
python backend/scripts/simulate_outage.py
\`\`\`

## Backpressure Handling

The system implements three layers of backpressure to ensure it never crashes under load:

### Layer 1 — Token Bucket Rate Limiter
Implemented at the HTTP ingestion layer in \`backend/app/services/rate_limiter.py\`.
- Global limit: 10,000 requests/sec
- Per-IP limit: 1,000 requests/sec
- Excess requests receive HTTP 429 immediately

### Layer 2 — asyncio.Queue (In-Memory Buffer)
Accepted signals are placed into an asyncio.Queue with a capacity of 50,000.
- The HTTP endpoint returns 202 Accepted instantly without waiting for DB writes
- If the queue is full, the system returns HTTP 503 gracefully — no crash
- This completely decouples signal ingestion from persistence latency

### Layer 3 — 5 Async Workers with Exponential Backoff
Five async workers drain the queue concurrently.
- Each worker retries failed DB writes up to 3 times
- Backoff: 0.2s → 0.4s → 0.8s
- Failed signals after 3 retries are logged and discarded gracefully

## Design Patterns

### Strategy Pattern — Alert Prioritization
\`AlertStrategySelector\` selects the correct alert class based on component type:
- \`P0CriticalAlert\` → RDBMS failures (immediate escalation)
- \`P1HighAlert\` → API, MCP Host, Async Queue, NoSQL
- \`P2MediumAlert\` → Cache failures
- \`P3LowAlert\` → Other components

### State Pattern — Work Item Lifecycle
\`WorkItemState\` enforces valid transitions only:
- \`OpenState\` → INVESTIGATING only
- \`InvestigatingState\` → RESOLVED only
- \`ResolvedState\` → CLOSED only (requires complete RCA)
- \`ClosedState\` → Terminal, no further transitions

## Debouncing

If 100 signals arrive for the same Component ID within 10 seconds, only 1 Work Item is created. All signals are linked to it in MongoDB via \`work_item_id\`.

Race condition prevention: Redis \`SETNX\` atomic lock ensures only one worker creates the Work Item even under concurrent load.

## Non-Functional Features (Bonus)

### Security
- Token bucket rate limiter prevents DDoS on ingestion endpoint
- Input validation via Pydantic on all API endpoints
- No raw SQL — SQLAlchemy ORM prevents SQL injection

### Performance
- Redis dashboard cache (5s TTL) eliminates DB queries on every UI refresh
- asyncio throughout — no blocking I/O anywhere
- Connection pooling on PostgreSQL (pool_size=10, max_overflow=20)
- MongoDB Motor async driver for non-blocking document writes

### Observability
- \`/health\` endpoint returns status + latency for all 3 data stores
- Throughput metrics printed to console every 5 seconds
- Structured logging with log levels throughout

### Resilience
- Exponential backoff retry on all DB writes (3 attempts)
- Graceful degradation — queue full returns 503, never crashes
- Docker restart: always on all services

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | /signals | Ingest a signal |
| GET | /health | Health check |
| GET | /dashboard | Cached dashboard state |
| GET | /work-items | List all work items |
| GET | /work-items/:id | Work item detail with signals |
| PATCH | /work-items/:id/status | Update status |
| POST | /work-items/:id/rca | Submit RCA |

## Project Structure

\`\`\`
ims-project/
├── backend/
│   ├── app/
│   │   ├── db/          # postgres, mongo, redis clients
│   │   ├── models/      # SQLAlchemy models + Pydantic schemas
│   │   ├── routers/     # FastAPI route handlers
│   │   └── services/    # Business logic (queue, processor, strategy, state)
│   ├── scripts/
│   │   └── simulate_outage.py
│   └── tests/
│       └── test_core.py  # 23 unit tests
├── frontend/             # React dashboard
├── docs/
│   └── planning.md       # Architecture decisions + prompts
└── docker-compose.yml
\`\`\`