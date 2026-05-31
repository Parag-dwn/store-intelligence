# System Architecture and Design — Store Intelligence

This document outlines the end-to-end design and system architecture of the Store Intelligence system. It describes how raw CCTV video inputs are transformed into live dashboard insights.

## End-to-End Data Flow

The system operates as a decoupled, asynchronous processing pipeline consisting of two main layers: **The Computer Vision Pipeline** (offline/batch processing) and **The FastAPI Intelligence API** (online analytics and dashboard serving).

```mermaid
graph TD
    subgraph Video Detection Layer (Offline Pipeline)
        A[Raw CCTV Footage CAM 1-5] --> B[detect.py: cv2.VideoCapture]
        B --> C[YOLOv8n: Person Detection]
        C --> D[tracker.py: ByteTrack + SessionTracker]
        D --> E[zone_classifier.py: Polygon Intersection]
        D --> F[staff_filter.py: Upper Torso Uniform Filter]
        E --> G[emit.py: Pydantic Validation]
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
    end

    subgraph Visualization Layer (HTML5 Live Dashboard)
        M --> Q[Live Dashboard UI]
        N --> Q
        O --> Q
        P --> Q
    end
```

---

## 1. Video Detection Layer (`pipeline/`)

This layer processes raw video streams frame-by-frame, performs tracking, and constructs state-change events.

*   **`detect.py` (Main Orchestrator)**: Reads the video stream, calculates the frames to sample (e.g. downsampling from 15 FPS to 5 FPS to reduce CPU overhead), runs YOLOv8 tracking, manages the frame time simulation, and handles final remaining track cleanups.
*   **`tracker.py` (`SessionTracker`)**: Maintains active trajectories in memory. It maps ephemeral detection track IDs to globally persistent `visitor_id` tokens. It holds a **3000ms grace window** to prevent occlusions from spawning new visitor IDs.
*   **`zone_classifier.py` (`ZoneClassifier`)**: Loads zone polygons from `data/store_layout.json` mapped to the specific camera ID. It maps the *bottom-center coordinate* of the person's bounding box (their feet) to check if they are standing inside designated zones (e.g. `SKINCARE`, `MAKEUP`, `BILLING_QUEUE`, `BILLING_COUNTER`).
*   **`staff_filter.py` (`StaffFilter`)**: Crops the upper 50% of the bounding box (torso region), converts the region to the HSV color space, and applies color range thresholds to detect if the shopper is wearing a blue uniform (indicating store staff).
*   **`emit.py` (`EventEmitter`)**: Builds the behavioral event dictionary, validates it against the Pydantic schema (`app/models.py`), writes the validated event to `output/events.jsonl`, and optionally posts it to the API endpoint in real-time.

---

## 2. API Analytics Layer (`app/`)

A highly scalable asynchronous FastAPI application serving analytics endpoints to power the store dashboard.

*   **`main.py` & `database.py`**: Initializes the SQLite database (`store_intelligence.db`), creates tables (`events` and `pos_transactions`), and compiles database indexes on startup to ensure sub-millisecond query execution.
*   **`ingestion.py` (`POST /events/ingest`)**: Receives JSON payloads containing batches of up to 500 events. Uses SQL `INSERT OR IGNORE` to guarantee strict ingestion idempotency (duplicate events are ignored safely).
*   **`metrics.py` (`GET /stores/{id}/metrics`)**: Computes real-time KPIs for the current calendar day:
    *   *Unique Visitors*: Counts distinct customer visitor IDs entering the store.
    *   *Conversion Rate*: Percentage of customer visitors today who ultimately purchased a product (correlating POS transaction timestamps with store visit windows).
    *   *Avg Dwell per Zone*: Aggregates average lingering time inside product zones in milliseconds.
    *   *Queue Depth*: Returns the latest tracked queue depth in the billing queue.
    *   *Abandonment Rate*: Ratio of billing queue abandons to joins today.
*   **`funnel.py` (`GET /stores/{id}/funnel`)**: Aggregates visitor counts across a session-based conversion funnel: `Entry → Zone Visit → Billing Queue → Purchase`, returning drop-off percentages for each step.
*   **`heatmap.py` (`GET /stores/{id}/heatmap`)**: Returns normalized frequency and dwell duration metrics per zone to visualize customer density.
*   **`anomalies.py` (`GET /stores/{id}/anomalies`)**: Scans real-time tables for critical patterns and returns active alerts:
    *   `BILLING_QUEUE_SPIKE` (Queue depth exceeds 5)
    *   `DEAD_ZONE` (No customer visits to a zone in the last 30 minutes)
    *   `CONVERSION_DROP` (Store conversion drops below the expected average)
*   **`health.py` (`GET /health`)**: Confirms API and database status. Implements `STALE_FEED` warning if no event has been received in the last 10 minutes.

---

## 3. UI Visualization Layer (`dashboard/`)

A modern, high-performance visual dashboard (built with clean Vanilla JS and Tailwind/CSS and visual charts like Chart.js) that:
1.  Polls the REST API every 5 seconds.
2.  Displays responsive, high-fidelity metric cards (Unique Visitors, Conversions, Queue Depth, Abandonment).
3.  Draws interactive, dynamic visualizations of the funnel and heatmaps.
4.  Renders alert banners for active anomalies, providing actionable insights for store management.
