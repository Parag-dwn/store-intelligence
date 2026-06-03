# 👁️ Store Intelligence — Retail Video Analytics & Business Intelligence Platform

Welcome to **Store Intelligence**, a production-ready, end-to-end retail analytics platform. This system utilizes advanced Computer Vision (YOLOv8 + ByteTrack) to process raw CCTV security footage, extract customer behavioral event streams, analyze checkout queue dynamics, and serve a real-time visualization dashboard to help retail managers optimize conversions and store performance.

---

## 🚀 Core Capabilities & Use Cases

This project is used to transform passive store security camera feeds into **actionable retail business intelligence**.

### 1. Customer Behavior & Foot Traffic Tracking
*   **Persistent Shopper Tracking**: Tracks unique visitors throughout the store using YOLOv8 person detection and ByteTrack bounding box tracking. Includes a **3000ms grace window** to maintain identity continuity during temporary occlusions.
*   **Spatial Zone Analytics**: Polygon-based zone mapping tracks when shoppers enter, dwell, and exit specific regions of interest (e.g., `SKINCARE`, `MAKEUP`, `BILLING_QUEUE`, `BILLING_COUNTER`).
*   **Staff Filtering**: Employs a custom HSV color filtering algorithm on the upper-torso region to automatically identify and exclude store staff wearing blue uniforms from the customer analytics.

### 2. Live Conversion & Queue Intelligence
*   **POS Transaction Correlation**: Dynamically matches and correlates computer-vision store entry data with POS billing receipts to calculate real-time **Conversion Rates**.
*   **Checkout Queue Dynamics**: Analyzes queue depth, average line lengths, and **Queue Abandonment Rates** (shoppers who joined the queue but left without purchasing).

### 3. Automated Anomaly & Operational Alerts
*   **Queue Spikes**: Sends warning alerts (`BILLING_QUEUE_SPIKE`) when queue size exceeds 5 shoppers, prompting managers to open extra cash registers.
*   **Dead Zones**: Automatically flags zones (`DEAD_ZONE`) that haven't received any customer visits for over 30 minutes, indicating layout blockages or merchandising issues.
*   **Stale Video Feeds**: Monitors the ingestion pipeline for any feed inactivity (`STALE_FEED`), warning operators of camera or processing offline states.

---

## 🛠️ Technology Stack
*   **AI & CV Core**: Python 3.12, Ultralytics YOLOv8 (`yolov8n.pt`), OpenCV (cv2), ByteTrack.
*   **Backend Server**: FastAPI, Uvicorn, Asynchronous SQLite (`aiosqlite`).
*   **Dependency Management**: Astral `uv` (for ultra-fast, lightweight dependency management and builds).
*   **Frontend Dashboard**: Vanilla HTML5, CSS3 (Premium dark-mode glassmorphic theme), Chart.js (for zone metrics).
*   **Containerization**: Docker Compose (Multi-container orchestration).

---

## 📐 System Architecture

The project consists of three cleanly decoupled layers:

```mermaid
graph TD
    subgraph Video Detection Layer (Offline Pipeline)
        A[Raw CCTV Footage CAM 1-5] --> B[detect.py: cv2.VideoCapture]
        B --> C[YOLOv8n: Person Tracking]
        C --> D[tracker.py: ByteTrack + SessionTracker]
        D --> E[zone_classifier.py: Polygon Intersection]
        D --> F[staff_filter.py: HSV Uniform Filter]
        E --> G[emit.py: Event Generation]
        F --> G
        G --> H[(output/events.jsonl)]
    end

    subgraph Intelligence API Layer (FastAPI REST Service)
        H --> I[POST /events/ingest]
        I --> J[(SQLite DB: store_intelligence.db)]
        K[(pos_transactions.csv)] --> L[Import Script / DB Ingest]
        L --> J
        J --> M[GET /stores/id/metrics]
        J --> N[GET /stores/id/funnel]
        J --> O[GET /stores/id/heatmap]
        J --> P[GET /stores/id/anomalies]
        J --> R[GET /stores]
    end

    subgraph Visualization Layer (HTML5 Live Dashboard)
        M --> Q[Live Dashboard UI]
        N --> Q
        O --> Q
        P --> Q
        R --> Q
    end
```

---

## 📂 Repository Structure

*   [**`pipeline/`**](file:///d:/store-intelligence/pipeline): Bounding-box detection, tracking, zone mapping, staff filtering, and event emission.
    *   [detect.py](file:///d:/store-intelligence/pipeline/detect.py): Main OpenCV and YOLOv8 frame-loop orchestrator.
    *   [tracker.py](file:///d:/store-intelligence/pipeline/tracker.py): Tracks persistent visitor IDs and applies occlusion grace periods.
    *   [zone_classifier.py](file:///d:/store-intelligence/pipeline/zone_classifier.py): Classifies shopper coordinates relative to polygon coordinates.
    *   [staff_filter.py](file:///d:/store-intelligence/pipeline/staff_filter.py): Applies color thresholding to detect staff shirts.
    *   [run_pipeline.py](file:///d:/store-intelligence/pipeline/run_pipeline.py): Batch automation to run the pipeline on CAM 1-5 videos.
*   [**`app/`**](file:///d:/store-intelligence/app): FastAPI web application and analytics layer.
    *   [main.py](file:///d:/store-intelligence/app/main.py): Registers routers and mounts the dashboard static files.
    *   [metrics.py](file:///d:/store-intelligence/app/metrics.py): Endpoint to aggregate sales and CV store metrics.
    *   [funnel.py](file:///d:/store-intelligence/app/funnel.py): Endpoint to compute Entry → Zone → Queue → Sale conversion drops.
    *   [heatmap.py](file:///d:/store-intelligence/app/heatmap.py): Endpoint to compile zone dwelling frequency and duration.
    *   [anomalies.py](file:///d:/store-intelligence/app/anomalies.py): Endpoint running queries for queue spikes, dead zones, and drops.
*   [**`dashboard/`**](file:///d:/store-intelligence/dashboard): Premium dashboard UI.
    *   [index.html](file:///d:/store-intelligence/dashboard/index.html): HTML structure with grid layouts and Chart.js canvases.
    *   [styles.css](file:///d:/store-intelligence/dashboard/styles.css): Custom dark-mode style sheets.
    *   [app.js](file:///d:/store-intelligence/dashboard/app.js): Polls API, handles dynamic store switching, and updates cards/charts.
*   [**`scripts/`**](file:///d:/store-intelligence/scripts): Utility scripts.
    *   [mock_data.py](file:///d:/store-intelligence/scripts/mock_data.py): Reads POS data, groups transactions, and seeds the DB.
    *   [seed_events.py](file:///d:/store-intelligence/scripts/seed_events.py): Seeds events parsed from pipeline runs.
*   [**`docs/`**](file:///d:/store-intelligence/docs): Architectural documentation.
    *   [DESIGN.md](file:///d:/store-intelligence/docs/DESIGN.md): Technical deep-dive on design decisions.
    *   [REFERENCE.md](file:///d:/store-intelligence/docs/REFERENCE.md): Code function reference mapping.

---

## 🏃 Running the Project

### Option A: Using Docker Compose (Recommended & Pre-configured)

The easiest way to run the entire backend API and Live Dashboard is with Docker Compose.

```bash
# 1. Build and start the services in detached mode
docker compose up -d

# 2. View running logs
docker compose logs -f
```
The REST API will start at **`http://localhost:8000`** and the dynamic glassmorphic Live Dashboard will be available at **`http://localhost:8000/dashboard/`**.

---

### Option B: Local Setup & Manual Run

#### 1. Setup Environment
Ensure you have Python 3.12 installed, then set up your environment using `uv` or `pip`:
```powershell
# Create and activate virtual environment
python -m venv .venv
.venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt
```

#### 2. Run the Video Pipeline
Run the automation orchestrator to process all raw camera feeds in `CCTV Footage/` and generate events:
```powershell
python pipeline/run_pipeline.py
```
This generates the events file in `output/events.jsonl`.

#### 3. Seed Database
Seed the processed behavioral events and transaction history into the SQLite database:
```powershell
# Seed transactions
python scripts/mock_data.py

# Seed CV events
python scripts/seed_events.py
```

#### 4. Launch the Server
```powershell
uvicorn app.main:app --reload --port 8000
```
Open **[http://localhost:8000/dashboard/](http://localhost:8000/dashboard/)** in your browser to view the Live Dashboard.

#### 5. Run Tests
Verify codebase correctness using pytest:
```powershell
python -m pytest -v
```

---

## 💡 Key Design Decisions
*   **CPU-Only PyTorch Optimization**: The Docker container is pre-optimized with the lightweight CPU-only version of PyTorch (`torch+cpu`). This saves over **2.5GB of disk space** and avoids high WSL/virtualization memory overhead crashes on development machines.
*   **Caching & Indexing**: SQLite is optimized with composite indexes (`idx_events_store_timestamp`, `idx_pos_store_timestamp`) to ensure metrics are calculated in **sub-millisecond** times, despite processing thousands of records.
