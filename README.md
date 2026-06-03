# 👁️ Store Intelligence — Retail Video Analytics & Business Intelligence Platform

Welcome to **Store Intelligence**, a production-ready, end-to-end retail analytics platform. This system uses advanced Computer Vision (YOLOv8 + ByteTrack) to process raw CCTV security footage, extract customer behavioral event streams, analyze checkout queue dynamics, and serve a real-time visualization dashboard to help retail managers optimize conversions and store performance.

---

## 🚀 Core Capabilities & Use Cases

This project transforms passive store security camera feeds into **actionable retail business intelligence**.

### 1. Customer Behavior & Foot Traffic Tracking
*   **Persistent Shopper Tracking**: Tracks unique visitors using YOLOv8 person detection and ByteTrack. Includes a **3000ms grace window** to maintain identity continuity during occlusions.
*   **Spatial Zone Analytics**: Polygon-based zone mapping tracks when shoppers enter, dwell, and exit regions of interest (e.g., `SKINCARE`, `MAKEUP`, `BILLING_QUEUE`, `BILLING_COUNTER`).
*   **Staff Filtering**: Custom HSV color filtering on the upper-torso region automatically identifies and excludes store staff from analytics.

### 2. Live Conversion & Queue Intelligence
*   **POS Transaction Correlation**: Dynamically correlates computer-vision store entry data with POS billing receipts to calculate real-time **Conversion Rates**.
*   **Checkout Queue Dynamics**: Analyzes queue depth, average line lengths, and **Queue Abandonment Rates**.

### 3. Automated Anomaly & Operational Alerts
*   **Queue Spikes**: Warning alerts (`BILLING_QUEUE_SPIKE`) when queue depth exceeds 5 shoppers.
*   **Dead Zones**: Flags zones (`DEAD_ZONE`) with no customer visits for over 30 minutes.
*   **Stale Video Feeds**: Monitors ingestion pipeline for feed inactivity (`STALE_FEED`).

---

## 🛠️ Technology Stack

| Layer | Technologies |
|---|---|
| **AI & CV Core** | Python 3.12, Ultralytics YOLOv8 (`yolov8n.pt`), OpenCV (cv2), ByteTrack |
| **Backend API** | FastAPI, Uvicorn, Asynchronous SQLite (`aiosqlite`) |
| **Frontend Dashboard** | Vanilla HTML5, CSS3 (glassmorphic dark theme), Chart.js, Font Awesome |
| **Containerization** | Docker Compose (multi-container orchestration) |
| **Dependency Management** | Astral `uv` / `pip` with `requirements.txt` |

---

## 📐 System Architecture

The project consists of three cleanly decoupled layers:

```mermaid
graph TD
    subgraph Video Detection Layer - Offline Pipeline
        A[Raw CCTV Footage CAM 1-5] --> B[detect.py: cv2.VideoCapture]
        B --> C[YOLOv8n: Person Tracking]
        C --> D[tracker.py: ByteTrack + SessionTracker]
        D --> E[zone_classifier.py: Polygon Intersection]
        D --> F[staff_filter.py: HSV Uniform Filter]
        E --> G[emit.py: Pydantic Event Validation]
        F --> G
        G --> H[(output/events.jsonl)]
    end

    subgraph Intelligence API Layer - FastAPI REST Service
        H --> I[POST /events/ingest]
        I --> J[(SQLite DB: store_intelligence.db)]
        K[(pos_transactions.csv)] --> L[scripts/mock_data.py]
        L --> J
        J --> M[GET /stores]
        J --> N[GET /stores/id/metrics]
        J --> O[GET /stores/id/funnel]
        J --> P[GET /stores/id/heatmap]
        J --> Q[GET /stores/id/anomalies]
        J --> R[GET /health]
    end

    subgraph Visualization Layer - HTML5 Live Dashboard
        M --> S[Live Dashboard UI]
        N --> S
        O --> S
        P --> S
        Q --> S
        R --> S
    end
```

---

## 📡 API Endpoints Reference

All endpoints are served at `http://localhost:8000`. Interactive Swagger docs available at `/docs`.

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/stores` | List all active store IDs |
| `GET` | `/stores/{store_id}/metrics` | Real-time KPIs: visitors, conversion rate, dwell per zone, queue depth, abandonment rate |
| `GET` | `/stores/{store_id}/funnel` | Conversion funnel: Entry → Zone Visit → Billing Queue → Purchase with drop-off % |
| `GET` | `/stores/{store_id}/heatmap` | Zone density heatmap: frequency, avg dwell, normalized scores, total sessions |
| `GET` | `/stores/{store_id}/anomalies` | Active anomaly alerts (queue spike, dead zones, conversion drop) |
| `GET` | `/health` | System health: DB status, service state, stale feed warnings |
| `POST` | `/events/ingest` | Batch ingest behavioral events (max 500 per batch, idempotent) |

> All store-specific endpoints support an optional `?date=YYYY-MM-DD` query parameter to filter data to a specific calendar day. Omitting it defaults to the latest day with data.

---

## 📊 Live Dashboard Features

The dashboard is served at **`http://localhost:8000/dashboard/`** and automatically polls all API endpoints every **5 seconds**.

### KPI Cards (6 metrics)
| Card | Source API | Description |
|------|-----------|-------------|
| Shoppers Today | `/metrics` | Unique non-staff visitors |
| Total Sessions | `/heatmap` | All sessions incl. re-entries |
| POS Transactions | `/funnel` | Completed purchases (Purchase stage count) |
| Conversion Rate | `/metrics` | POS purchases ÷ unique visitors |
| Active Queue Depth | `/metrics` | Current billing line length |
| Queue Abandonment | `/metrics` | Drop-out rate from checkout queue |

### Visualizations
*   **Conversion Funnel Bars** — Horizontal bar chart showing visitor counts per funnel stage (Entry → Zone Visit → Billing Queue → Purchase), color-coded per stage with drop-off % warnings.
*   **Funnel Stage Doughnut** — Donut chart with custom legend showing stage-wise distribution of visitors.
*   **Zone Density Heatmap** — Ranked list of zones with visit frequency chips, average dwell time, and a dynamic cool-to-hot color gradient bar (blue = low, red = high traffic).
*   **Avg Dwell Duration Chart** — Bar chart showing average dwell seconds per zone with heat-coded colors from `/metrics → avg_dwell_per_zone`.
*   **Active Anomalies Panel** — Live-updating alert list sorted by severity (CRITICAL → WARN → INFO) with severity chips and suggested actions.
*   **System Health Panel** — Appears automatically when the `/health` endpoint reports warnings (stale feeds, DB errors). Shows DB status badge and all warning messages.

### Interactive Controls
*   **Store Selector** — Dropdown populated from `/stores` to switch between store IDs without reloading.
*   **Date Picker** — Filter all API calls to a specific date (`?date=YYYY-MM-DD`). Includes a reset button to return to the latest available day.
*   **Live Pulse Indicator** — Green pulse dot turns red on connection loss.
*   **Sync Spinner** — Animated rotation on every refresh cycle with timestamp.

---

## 📂 Repository Structure

```
store-intelligence/
├── pipeline/                   # CV detection & event emission
│   ├── detect.py               # Main YOLOv8 + frame-loop orchestrator
│   ├── tracker.py              # ByteTrack + SessionTracker (persistent visitor IDs)
│   ├── zone_classifier.py      # Polygon-based spatial zone mapping
│   ├── staff_filter.py         # HSV uniform color staff detection
│   ├── emit.py                 # Pydantic event validation & JSONL serialization
│   └── run_pipeline.py         # Batch runner for all 5 camera feeds
│
├── app/                        # FastAPI analytics & REST API
│   ├── main.py                 # Router registration + dashboard static mount
│   ├── database.py             # DB init, table creation, composite indexes
│   ├── models.py               # BehavioralEvent Pydantic schema
│   ├── ingestion.py            # POST /events/ingest (idempotent batch ingest)
│   ├── metrics.py              # GET /stores/{id}/metrics
│   ├── funnel.py               # GET /stores/{id}/funnel
│   ├── heatmap.py              # GET /stores/{id}/heatmap (+ total_sessions)
│   ├── anomalies.py            # GET /stores/{id}/anomalies
│   └── health.py               # GET /health (DB + stale feed checks)
│
├── dashboard/                  # HTML5 live dashboard (served at /dashboard/)
│   ├── index.html              # Semantic layout: KPIs, charts, anomalies, health panel
│   ├── styles.css              # Dark-mode glassmorphic design system
│   └── app.js                  # API polling, chart rendering, all 6 endpoints consumed
│
├── scripts/                    # Utility & seeding scripts
│   ├── mock_data.py            # Seeds POS transactions into the database
│   └── seed_events.py          # Seeds CV pipeline events from events.jsonl
│
├── data/                       # Static store configuration
│   └── store_layout.json       # Zone polygon definitions per camera
│
├── docs/                       # Architecture & technical documentation
│   ├── DESIGN.md               # System design deep-dive & data flow
│   ├── REFERENCE.md            # Full function reference & operations manual
│   └── CHOICES.md              # Architectural decision records (ADRs)
│
├── tests/                      # Pytest test suite
├── output/                     # Pipeline output (events.jsonl)
├── store_intelligence.db       # SQLite database (auto-created)
├── yolov8n.pt                  # Pre-trained YOLOv8 nano model weights
├── requirements.txt            # Python dependencies
├── Dockerfile                  # Container image definition
└── docker-compose.yml          # Multi-service orchestration
```

---

## 🏃 Running the Project

### Option A: Docker Compose (Recommended)

The easiest way to run the entire backend API and Live Dashboard.

```bash
# Build and start all services in detached mode
docker compose up -d

# Stream live logs
docker compose logs -f

# Stop all services
docker compose down
```

The REST API starts at **`http://localhost:8000`** and the Live Dashboard at **`http://localhost:8000/dashboard/`**.

---

### Option B: Local Development Setup

#### 1. Environment Setup

```powershell
# Create and activate virtual environment
python -m venv .venv
.venv\Scripts\activate

# Install all dependencies
pip install -r requirements.txt
```

#### 2. Run the Video Pipeline

Process all 5 camera feeds in `CCTV Footage/` and generate behavioral events:

```powershell
python pipeline/run_pipeline.py
```

This generates `output/events.jsonl`. To control processing speed, adjust `target_fps` in `run_pipeline.py` (e.g., `0.5` for fast verification, `5.0` for higher fidelity).

#### 3. Seed the Database

```powershell
# Seed POS transaction data
python scripts/mock_data.py

# Seed CV behavioral events
python scripts/seed_events.py
```

#### 4. Launch the API Server

```powershell
.venv\Scripts\uvicorn app.main:app --reload --port 8000
```

> Open **[http://localhost:8000/dashboard/](http://localhost:8000/dashboard/)** for the Live Dashboard.
> Open **[http://localhost:8000/docs](http://localhost:8000/docs)** for interactive API documentation.

#### 5. Run the Test Suite

```powershell
python -m pytest -v
```

---

## 💡 Key Design Decisions

*   **CPU-Only PyTorch**: Docker is pre-configured with the lightweight CPU-only PyTorch build, saving **2.5GB+** of disk space and avoiding GPU/WSL overhead on development machines.
*   **Async SQLite Indexing**: Composite indexes on `(store_id, timestamp)`, `(visitor_id)`, and `(event_type)` keep all analytics queries under **1ms** even with hundreds of thousands of events.
*   **Idempotent Ingestion**: `INSERT OR IGNORE` on `event_id` (UUIDv4) guarantees zero duplicate metrics even if the same batch is re-sent on network retries.
*   **Dynamic Date Filtering**: All store analytics endpoints accept a `?date=YYYY-MM-DD` parameter. The API resolves the latest available day automatically when no date is provided.
*   **Full API Utilization in Dashboard**: The dashboard (`app.js`) calls all 6 endpoints on every 5-second cycle: `/stores`, `/metrics`, `/funnel`, `/heatmap`, `/anomalies`, and `/health` — displaying every field returned.

---

## 📖 Further Documentation

| Document | Description |
|---|---|
| [DESIGN.md](docs/DESIGN.md) | End-to-end data flow, component responsibilities, and layer architecture |
| [REFERENCE.md](docs/REFERENCE.md) | Complete function reference for every module + full operations manual |
| [CHOICES.md](docs/CHOICES.md) | Architectural decision records: model choice, event schema, database selection |
