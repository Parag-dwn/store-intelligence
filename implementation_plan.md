# Store Intelligence — Purplle Tech Challenge 2026

Build a complete pipeline: **Raw CCTV Footage → Detection Layer → Event Stream → Intelligence API → Live Dashboard**.

## Overview

We start with 5 raw CCTV clips (CAM 1–5) and must deliver:
1. **Part A (30 pts)**: Detection pipeline — person detection, tracking, zone classification, staff filtering, re-ID
2. **Part B (35 pts)**: FastAPI REST API — ingest events, compute metrics, funnel, heatmap, anomalies
3. **Part C (20 pts)**: Docker containerisation, structured logging, tests, idempotency
4. **Part D (15 pts)**: DESIGN.md + CHOICES.md + prompt blocks in test files
5. **Part E (+10 bonus)**: Live dashboard with real-time metric updates

> [!IMPORTANT]
> **Missing dataset files**: The zip only contains 5 `.mp4` files. The problem statement mentions `store_layout.json`, `pos_transactions.csv`, `sample_events.jsonl`, and `assertions.py` as part of the dataset. We will need to **create realistic versions** of these files based on the schema/examples in the problem statement, since they were not provided in the download.

## Open Questions

> [!IMPORTANT]
> 1. **Camera-to-store mapping**: The zip has `CAM 1.mp4` through `CAM 5.mp4` but the problem says "5 stores, 3 camera angles each". We only have 5 clips total. Should we treat this as **1 store with 5 cameras** or map them differently? My assumption: **1 store (`STORE_BLR_002`)** with cameras mapped as:
>    - CAM 1 → `CAM_ENTRY_01` (Entry/Exit)
>    - CAM 2 → `CAM_FLOOR_01` (Main floor)
>    - CAM 3 → `CAM_FLOOR_02` (Main floor)
>    - CAM 4 → `CAM_BILLING_01` (Billing area)
>    - CAM 5 → `CAM_BILLING_02` (Billing area)
>
> 2. **GPU availability**: Do you have a CUDA-capable GPU? YOLOv8 runs on CPU but will be significantly slower for 5×20min clips. This affects whether we use `yolov8n` (nano) vs `yolov8s` (small).
>
> 3. **Python version**: Your system has Python 3.12. The project will use Python 3.12 in Docker as well. Any preference otherwise?

---

## Proposed Changes

### 1. Project Structure

#### [NEW] Full project layout

```
d:\store-intelligence\
├── pipeline/
│   ├── detect.py          # YOLOv8 detection + ByteTrack tracking
│   ├── tracker.py         # Re-ID / trajectory-based tracking logic
│   ├── zone_classifier.py # Zone assignment based on store_layout.json
│   ├── staff_filter.py    # Staff detection (uniform-based classifier)
│   ├── emit.py            # Event schema construction + JSONL emission
│   ├── config.py          # Pipeline configuration
│   └── run.sh / run.py    # One command to process all clips → events
├── app/
│   ├── main.py            # FastAPI entrypoint with middleware
│   ├── models.py          # Pydantic event schema + response models
│   ├── database.py        # SQLite/async database setup
│   ├── ingestion.py       # POST /events/ingest — validate, dedup, store
│   ├── metrics.py         # GET /stores/{id}/metrics
│   ├── funnel.py          # GET /stores/{id}/funnel — session-based
│   ├── heatmap.py         # GET /stores/{id}/heatmap
│   ├── anomalies.py       # GET /stores/{id}/anomalies
│   └── health.py          # GET /health
├── dashboard/
│   ├── index.html         # Web-based live dashboard
│   ├── app.js             # Real-time chart updates via SSE/polling
│   └── styles.css         # Dashboard styling
├── tests/
│   ├── test_pipeline.py   # Pipeline unit tests + prompt blocks
│   ├── test_ingestion.py  # Ingest endpoint tests (idempotency, validation)
│   ├── test_metrics.py    # Metrics endpoint tests
│   ├── test_funnel.py     # Funnel + session dedup tests
│   ├── test_anomalies.py  # Anomaly detection tests
│   └── conftest.py        # Shared fixtures
├── data/
│   ├── store_layout.json  # Zone definitions (we create this)
│   ├── pos_transactions.csv # POS records (we create this)
│   └── sample_events.jsonl  # Sample events for validation
├── output/
│   └── events.jsonl       # Pipeline output (generated)
├── docs/
│   ├── DESIGN.md          # Architecture + AI-assisted decisions
│   └── CHOICES.md         # 3 decisions with full reasoning
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
└── README.md
```

---

### 2. Data Files (Missing from dataset)

#### [NEW] `data/store_layout.json`
- Define `STORE_BLR_002` with zone definitions matching our camera layout
- Zones: `ENTRY`, `SKINCARE`, `HAIRCARE`, `MAKEUP`, `FRAGRANCES`, `BILLING`
- Include camera coverage mapping and open hours

#### [NEW] `data/pos_transactions.csv`
- Create ~50 realistic POS transactions spread across the footage time window
- Format: `store_id, transaction_id, timestamp, basket_value_inr`

#### [NEW] `data/sample_events.jsonl`
- Generate 200 sample events matching the required schema for validation

---

### 3. Part A — Detection Pipeline

#### Technology Stack
| Component | Choice | Rationale |
|-----------|--------|-----------|
| **Detection** | YOLOv8n (ultralytics) | Best speed/accuracy for person detection; COCO pre-trained |
| **Tracking** | ByteTrack (via ultralytics) | Integrated with YOLO, handles occlusion well |
| **Re-ID** | Trajectory + appearance hash | Bounding box IoU + histogram for re-entry detection |
| **Staff filter** | Color histogram of torso region | Staff typically wear uniforms; classify by dominant torso color |
| **Zone assignment** | Polygon containment (shapely) | Map bbox center to zone polygons from store_layout.json |

#### [NEW] `pipeline/detect.py`
- Load YOLOv8 model, process each frame at configurable FPS (e.g., every 2nd frame = 7.5 fps processing)
- Run detection → tracking → zone classification → event emission
- Handle edge cases: group entry (multiple ENTRY events), partial occlusion (confidence scores)

#### [NEW] `pipeline/tracker.py`
- Wrap ByteTrack results with session management
- Maintain `visitor_id` → track_id mapping
- Detect re-entry: if a track exits and a new track with similar appearance enters within 60s, emit REENTRY

#### [NEW] `pipeline/zone_classifier.py`
- Load zone polygons from `store_layout.json`
- For each tracked person, determine which zone their bbox center falls in
- Track zone transitions → emit `ZONE_ENTER`, `ZONE_EXIT`, `ZONE_DWELL` events

#### [NEW] `pipeline/staff_filter.py`
- Extract torso region from each tracked person's bbox
- Compute color histogram → classify as staff if dominant color matches known uniform colors
- Set `is_staff=true` on all events for classified staff

#### [NEW] `pipeline/emit.py`
- Construct events in the required JSON schema
- Write to `output/events.jsonl`
- Also support HTTP POST to `/events/ingest` for real-time mode (Part E)

#### [NEW] `pipeline/run.py`
- CLI entry point: `python pipeline/run.py --input "CCTV Footage/" --output output/events.jsonl`
- Process all 5 clips sequentially
- Show progress bar

---

### 4. Part B — Intelligence API (FastAPI)

#### [NEW] `app/main.py`
- FastAPI app with structured logging middleware
- CORS enabled for dashboard
- Mount all routers

#### [NEW] `app/models.py`
- Pydantic models matching the event schema
- Response models for each endpoint
- Validation rules

#### [NEW] `app/database.py`
- SQLite database with async support (aiosqlite)
- Tables: `events`, `pos_transactions`
- Indexes on `store_id`, `visitor_id`, `event_type`, `timestamp`

#### [NEW] `app/ingestion.py` — `POST /events/ingest`
- Accept batch of up to 500 events
- Validate each event against schema
- Deduplicate by `event_id` (idempotent)
- Return structured response: `{accepted: N, rejected: N, errors: [...]}`

#### [NEW] `app/metrics.py` — `GET /stores/{id}/metrics`
- **unique_visitors**: Count distinct `visitor_id` where `is_staff=false`, today
- **conversion_rate**: Visitors in billing zone within 5min of POS transaction / total visitors
- **avg_dwell_per_zone**: Average `dwell_ms` grouped by `zone_id`
- **queue_depth**: Latest `queue_depth` from `BILLING_QUEUE_JOIN` events
- **abandonment_rate**: `BILLING_QUEUE_ABANDON` / (`BILLING_QUEUE_JOIN` + billing completions)

#### [NEW] `app/funnel.py` — `GET /stores/{id}/funnel`
- Session-based funnel: `Entry → Zone Visit → Billing Queue → Purchase`
- Count sessions at each stage, compute drop-off %
- Re-entries must not double-count (use first ENTRY per visitor_id)

#### [NEW] `app/heatmap.py` — `GET /stores/{id}/heatmap`
- Zone visit frequency + avg dwell, normalized 0–100
- Include `data_confidence` flag if <20 sessions

#### [NEW] `app/anomalies.py` — `GET /stores/{id}/anomalies`
- **BILLING_QUEUE_SPIKE**: queue_depth > 2× avg
- **CONVERSION_DROP**: today's rate < 7-day avg - 2σ
- **DEAD_ZONE**: no visits to zone in 30+ min
- **STALE_FEED**: last event > 10 min ago
- Include severity (INFO/WARN/CRITICAL) + `suggested_action`

#### [NEW] `app/health.py` — `GET /health`
- Service status, DB connectivity
- Last event timestamp per store
- STALE_FEED warning if >10 min lag

---

### 5. Part C — Production Readiness

#### [NEW] `Dockerfile`
- Multi-stage build: Python 3.12-slim base
- Install ultralytics + dependencies
- Copy app + pipeline code

#### [NEW] `docker-compose.yml`
- Service: `api` (FastAPI on port 8000)
- Service: `dashboard` (static files on port 3000, optional nginx)
- Volume mount for CCTV footage and output

#### [NEW] `requirements.txt`
- Core: `fastapi`, `uvicorn`, `pydantic`, `aiosqlite`
- Pipeline: `ultralytics`, `opencv-python-headless`, `numpy`, `shapely`
- Testing: `pytest`, `pytest-asyncio`, `httpx`

#### Structured Logging
- Every request: `trace_id`, `store_id`, `endpoint`, `latency_ms`, `event_count`, `status_code`
- JSON format via `structlog`

---

### 6. Part D — AI Engineering Documentation

#### [NEW] `docs/DESIGN.md`
- Architecture overview with data flow diagram
- Component descriptions
- **AI-Assisted Decisions** section: 2-3 decisions where LLM shaped design

#### [NEW] `docs/CHOICES.md`
- **Choice 1**: Detection model — YOLOv8n vs alternatives
- **Choice 2**: Event schema design rationale
- **Choice 3**: API architecture — SQLite vs Postgres, sync vs async

#### Prompt blocks in test files
- Each test file starts with `# PROMPT: ...` and `# CHANGES MADE: ...`

---

### 7. Part E — Live Dashboard (Bonus)

#### [NEW] `dashboard/index.html` + `app.js` + `styles.css`
- Web UI with real-time metric cards
- Charts: visitor count, conversion funnel, zone heatmap
- Auto-refresh via polling `/stores/{id}/metrics` every 5s
- Dark theme, glassmorphism, smooth animations
- Technologies: Vanilla JS + Chart.js for charts

---

## Verification Plan

### Automated Tests
```bash
# Run all tests
pytest tests/ -v --cov=app --cov-report=term-missing

# Key test scenarios:
# - Idempotent ingestion (POST same events twice → no duplicates)
# - Empty store metrics (zero visitors, zero purchases)
# - All-staff clip (no customer metrics)
# - Re-entry in funnel (not double-counted)
# - Schema validation (malformed events rejected)
# - Health endpoint accuracy
```

### Docker Verification
```bash
docker compose up --build
# Verify: POST /events/ingest with sample events
# Verify: GET /stores/STORE_BLR_002/metrics returns valid JSON
# Verify: GET /health returns service status
```

### Pipeline Verification
```bash
python pipeline/run.py --input "CCTV Footage/" --output output/events.jsonl
# Verify: events.jsonl is valid JSONL
# Verify: All required event types present
# Verify: visitor_ids are consistent within sessions
```

### Manual Verification
- Run pipeline on one clip, visually inspect event output
- Open dashboard in browser, verify real-time updates
- Test acceptance gate criteria

---

## Execution Order

1. **Phase 1**: Create data files (`store_layout.json`, `pos_transactions.csv`, `sample_events.jsonl`)
2. **Phase 2**: Build FastAPI app (Part B) — models, database, all endpoints
3. **Phase 3**: Build detection pipeline (Part A) — detect, track, emit
4. **Phase 4**: Production readiness (Part C) — Docker, tests, logging
5. **Phase 5**: Documentation (Part D) — DESIGN.md, CHOICES.md
6. **Phase 6**: Live dashboard (Part E) — web UI
7. **Phase 7**: Integration test — pipeline → API → dashboard end-to-end
