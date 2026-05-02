# IMS — Architecture, Prompts & Planning

## Tech Stack Rationale
- **FastAPI + asyncio**: Async-first framework for high-throughput ingestion
- **PostgreSQL (TimescaleDB)**: Transactional Source of Truth for Work Items and RCA. TimescaleDB adds native timeseries aggregation support.
- **MongoDB**: Data Lake for raw signal payloads — high write volume, schema-flexible, indexed by work_item_id and component_id
- **Redis**: Two roles — debounce state (atomic SETNX lock, 30s TTL per component_id) and dashboard hot-path cache (5s TTL)
- **React**: Incident dashboard with live feed, detail view, and RCA form

## Architecture Diagram
HTTP POST /signals
↓
Rate Limiter (Token Bucket — 10k/sec global, 1k/sec per IP)
↓
asyncio.Queue (50,000 buffer — backpressure layer)
↓
5 Async Workers (exponential backoff retry)
↓
Redis SETNX Lock (atomic debounce per component_id)
↓
New incident? YES → AlertStrategy → WorkItem (PostgreSQL)
NO  → link to existing WorkItem
↓
MongoDB — raw signal stored as audit log
↓
Redis dashboard cache invalidated

## Design Patterns

### Strategy Pattern — Alerting
AlertStrategySelector picks the correct alert class based on component type:
- P0CriticalAlert → RDBMS failures (page immediately)
- P1HighAlert → API, MCP Host, Async Queue, NoSQL
- P2MediumAlert → Cache failures
- P3LowAlert → Other components

### State Pattern — Work Item Lifecycle
WorkItemState enforces valid transitions only:
- OpenState → can only go to INVESTIGATING
- InvestigatingState → can only go to RESOLVED
- ResolvedState → can only go to CLOSED (requires complete RCA)
- ClosedState → terminal, no further transitions

## Backpressure Handling

Three layers:
1. **Token bucket rate limiter** at the HTTP layer — rejects excess with HTTP 429
2. **asyncio.Queue (50k capacity)** buffers accepted signals so DB slowness never crashes ingestion
3. **5 async workers** drain the queue with exponential backoff (3 retries: 0.2s → 0.4s → 0.8s)

If queue fills (50k signals), new signals return HTTP 503 — graceful degradation, no crash.

## Debounce Race Condition Fix

Original implementation had a race condition where multiple workers could each create a
Work Item for the same component. Fixed using Redis SETNX as an atomic lock:
- First worker wins lock → creates Work Item → writes debounce key
- All other workers wait 150ms → read debounce key → link to existing Work Item

## Setup Instructions

```bash
docker compose up --build
```

Services:
- Backend API: http://localhost:8000
- Frontend: http://localhost:3000
- API Docs: http://localhost:8000/docs

## Running Tests

```bash
docker exec ims_backend pytest tests/ -v
```

## Running Simulation

```bash
python backend/scripts/simulate_outage.py
```