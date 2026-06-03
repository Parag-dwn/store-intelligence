# System Architecture and Design — Store Intelligence

This document outlines the end-to-end design and system architecture of the Store Intelligence platform. It describes how raw CCTV video inputs are transformed into live dashboard insights across three decoupled layers.

## End-to-End Data Flow

The system operates as a decoupled, asynchronous processing pipeline: **The Computer Vision Pipeline** (offline/batch), **The FastAPI Intelligence API** (online analytics), and **The HTML5 Live Dashboard** (real-time visualization).

```mermaid
graph TD
    subgraph Video Detection Layer - Offline Pipeline
        A[Raw CCTV Footage CAM 1-5] --> B[detect.py: cv2.VideoCapture]
        B --> C[YOLOv8n: Person Detection + ByteTrack]
        C --> D[tracker.py: SessionTracker]
        D --> E[zone_classifier.py: Polygon Intersection]
        D --> F[staff_filter.py: Upper Torso HSV Filter]
        E --> G[emit.py: Pydantic Validation + JSONL]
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
        M --> S[Store Selector Dropdown]
        N --> T[6 KPI Cards + Dwell Chart]
        O --> U[Funnel Bars + Doughnut Chart]
        P --> V[Zone Heatmap + Session KPI]
        Q --> W[Anomalies Panel]
        R --> X[System Health Banner]
        S & T & U & V & W & X --> Y[Live Dashboard UI at /dashboard/]
    end
```

---

## 1. Video Detection Layer (`pipeline/`)

This layer processes raw video streams frame-by-frame, performs tracking, and constructs state-change events.

*   **`detect.py` (Main Orchestrator)**: Reads the video stream, calculates frames to sample (downsampling from 15 FPS to 5 FPS to reduce CPU overhead), runs YOLOv8 tracking, manages frame time simulation, and handles final track cleanups.
*   **`tracker.py` (`SessionTracker`)**: Maintains active trajectories in memory. Maps ephemeral detection track IDs to globally persistent `visitor_id` tokens. Holds a **3000ms grace window** to prevent occlusions from spawning new visitor IDs.
*   **`zone_classifier.py` (`ZoneClassifier`)**: Loads zone polygons from `data/store_layout.json` mapped to the specific camera ID. Uses the *bottom-center coordinate* of each bounding box (the person's feet) to check zone containment via Shapely polygon intersection.
*   **`staff_filter.py` (`StaffFilter`)**: Crops the upper 50% of the bounding box (torso region), converts to HSV color space, and applies color range thresholds to detect blue staff uniforms. Returns `True` if uniform pixels cover more than 20% of the crop area.
*   **`emit.py` (`EventEmitter`)**: Builds the behavioral event dictionary, validates it against the Pydantic schema (`app/models.py`), writes to `output/events.jsonl`, and optionally posts to the API endpoint in real-time.

### Event Types Emitted

| Event Type | Trigger Condition |
|---|---|
| `ENTRY` | Visitor bounding box first detected in frame |
| `ZONE_ENTER` | Visitor's feet cross into a polygon zone boundary |
| `ZONE_DWELL` | Visitor remains in same zone for ≥ 30 seconds |
| `ZONE_EXIT` | Visitor's feet leave current zone |
| `BILLING_QUEUE_JOIN` | Visitor enters `BILLING_QUEUE` zone |
| `BILLING_QUEUE_ABANDON` | Visitor exits `BILLING_QUEUE` without completing purchase |
| `EXIT` | Visitor track expires beyond the grace window |

---

## 2. API Analytics Layer (`app/`)

A highly scalable asynchronous FastAPI application serving analytics endpoints. All store-level endpoints accept an optional `?date=YYYY-MM-DD` query parameter; if omitted, the API dynamically resolves the latest available day using `get_target_date()` in `database.py`.

*   **`main.py` & `database.py`**: Initializes the SQLite database (`store_intelligence.db`), creates tables (`events` and `pos_transactions`), and compiles composite indexes on startup.

*   **`ingestion.py` (`POST /events/ingest`)**: Accepts batches of up to 500 events. Uses `INSERT OR IGNORE` on `event_id` for strict idempotency. Returns counts of accepted, rejected, and errored events.

*   **`metrics.py` (`GET /stores/{id}/metrics`)**: Computes real-time KPIs:
    *   `unique_visitors` — Distinct customer `visitor_id`s on `ENTRY` events today.
    *   `conversion_rate` — POS transaction count ÷ unique visitors.
    *   `avg_dwell_per_zone` — Average dwell milliseconds grouped by `zone_id`.
    *   `queue_depth` — Latest `queue_depth` value from `BILLING_QUEUE_JOIN` events.
    *   `abandonment_rate` — `BILLING_QUEUE_ABANDON` ÷ `BILLING_QUEUE_JOIN`.

*   **`funnel.py` (`GET /stores/{id}/funnel`)**: Aggregates visitor counts across four funnel stages and computes inter-stage drop-off percentages:
    ```
    Entry → Zone Visit → Billing Queue → Purchase
    ```
    The `Purchase` count equals the number of POS transactions. The `Purchase` stage count is also used by the dashboard as the **POS Transactions KPI**.

*   **`heatmap.py` (`GET /stores/{id}/heatmap`)**: Returns per-zone frequency, average dwell, and a `normalized_score` (0–100, relative to the highest-visited zone). Also returns:
    *   `total_sessions` — Distinct non-staff visitors tracked (used as the **Total Sessions KPI** in the dashboard).
    *   `data_confidence` — `true` when `total_sessions ≥ 20`.

*   **`anomalies.py` (`GET /stores/{id}/anomalies`)**: Scans active records and returns a list of anomaly objects with `type`, `severity`, `description`, and `suggested_action`:
    *   `BILLING_QUEUE_SPIKE` (`WARN`) — Queue depth exceeds 5.
    *   `DEAD_ZONE` (`WARN`) — No visits to a zone in over 30 minutes.
    *   `CONVERSION_DROP` (`INFO`) — Conversion tracking below expected average.

*   **`health.py` (`GET /health`)**: Returns the overall system status:
    *   `status` — `"ok"` or `"error"`.
    *   `database` — `"connected"` or error string.
    *   `warnings` — List of `STALE_FEED` strings for stores where the last event is 10–43200 minutes old (10 min to 30 days; feeds older than 30 days are treated as historical datasets and excluded).

---

## 3. UI Visualization Layer (`dashboard/`)

A modern, high-performance dashboard built with Vanilla HTML5, CSS3, and Chart.js that consumes **all 6 API endpoints** on every 5-second polling cycle.

### Dashboard Sections

| Section | Source Endpoint | What's Displayed |
|---|---|---|
| Health Banner | `GET /health` | DB status badge, service status, all `STALE_FEED` warning messages. Only visible when issues exist. |
| KPI — Shoppers Today | `GET /metrics` | `unique_visitors` animated counter |
| KPI — Total Sessions | `GET /heatmap` | `total_sessions` animated counter |
| KPI — POS Transactions | `GET /funnel` | `Purchase` stage count animated counter |
| KPI — Conversion Rate | `GET /metrics` | `conversion_rate × 100` animated percentage |
| KPI — Queue Depth | `GET /metrics` | `queue_depth` animated counter |
| KPI — Queue Abandonment | `GET /metrics` | `abandonment_rate × 100` animated percentage |
| Funnel Bars | `GET /funnel` | Horizontal bars per stage, drop-off %, color-coded per stage |
| Funnel Doughnut | `GET /funnel` | Donut chart with custom legend showing stage visitor distribution |
| Zone Heatmap | `GET /heatmap` | Ranked zones with visit frequency chip, avg dwell chip, heat-gradient bar |
| Dwell Duration Chart | `GET /metrics` | Bar chart of `avg_dwell_per_zone` in seconds, heat-coded by magnitude |
| Anomalies Panel | `GET /anomalies` | Sorted list (CRITICAL → WARN → INFO), severity chips, descriptions, actions |
| Store Selector | `GET /stores` | Dropdown populated dynamically from available store IDs |

### Interactive Features
*   **Date Picker**: Passes `?date=YYYY-MM-DD` to `/metrics`, `/funnel`, and `/heatmap`. Clear button resets to latest day.
*   **Store Selector**: Switches the active `store_id` used in all store-specific API calls.
*   **Skeleton Loaders**: Shimmer placeholders shown before the first successful data fetch.
*   **Live Pulse Dot**: Green = connected, Red = API unreachable.

### Design System
Built with a **dark-mode glassmorphic** design system:
*   CSS custom properties (`--bg-main`, `--accent-indigo`, `--color-success`, etc.)
*   Backdrop blur (`backdrop-filter: blur(18px)`) glassmorphic cards
*   Smooth counter animations with easing functions
*   Responsive grid breakpoints at 1050px and 768px
*   Font: **Outfit** (Google Fonts) for premium typographic feel
