# Store Intelligence — Codebase Function Reference & Running Guide

This reference guide provides a complete mapping of all functions in the Store Intelligence pipeline, detailing their purpose, inputs, outputs, execution logic, and an end-to-end operation manual.

---

## 1. Video Detection & Processing Pipeline (`pipeline/`)

### Main CV Orchestration

#### `detect.py`

##### [process_video()](file:///d:/store-intelligence/pipeline/detect.py#L15-L131)
*   **Purpose**: Orchestrates the frame-by-frame processing of a CCTV video feed. It coordinates YOLOv8 person detection, ByteTrack tracking, upper-torso uniform checking, and polygon zone mapping to construct behavioral events.
*   **Parameters**:
    *   `video_path` (`str`): Absolute or relative filesystem path to the target `.mp4` video file.
    *   `store_id` (`str`): Unique identifier of the store (e.g., `'ST1008'`).
    *   `camera_id` (`str`): Unique identifier of the camera feed (e.g., `'CAM_ENTRY_01'`).
    *   `output_file` (`str`): Path to save the output JSONL file (e.g., `'output/events.jsonl'`).
    *   `target_fps` (`float`, optional): Max processing frame rate. Used to skip frames and optimize CPU performance. Defaults to `None` (processes all frames).
    *   `grace_period_ms` (`int`, optional): Time in milliseconds to persist a tracking session when a visitor is briefly occluded or lost. Defaults to `3000`.
*   **Output**: `None`. Emits events directly to `output_file` (appended as JSON Lines).
*   **Execution Logic**:
    1. Opens the video capture stream using `cv2.VideoCapture`.
    2. Calculates the frame skipping interval based on target and video FPS.
    3. Feeds sampled frames into `YOLO('yolov8n.pt').track` with standard ByteTrack parameters enabled (`persist=True`).
    4. Feeds active tracks into the `SessionTracker` to obtain unique, consistent visitor sessions.
    5. Resolves spatial zone containment per person using `ZoneClassifier`.
    6. Identifies staff members using the `StaffFilter` upper-torso HSV algorithm.
    7. Emits `ENTRY`, `ZONE_ENTER`, `ZONE_EXIT`, `ZONE_DWELL`, `BILLING_QUEUE_JOIN`, `BILLING_QUEUE_ABANDON`, and `EXIT` events.

---

### Core Session Management

#### `tracker.py`

##### [SessionTracker.get_or_create_visitor()](file:///d:/store-intelligence/pipeline/tracker.py#L20-L43)
*   **Purpose**: Resolves local computer-vision frame track IDs to a persistent, globally unique `visitor_id` token while evaluating staff filter criteria on first entry.
*   **Parameters**:
    *   `track_id` (`int`): Bounding box trajectory ID assigned by the YOLO/ByteTrack algorithm.
    *   `bbox` (`list`): Coordinate list `[x1, y1, x2, y2]` bounding the detected person.
    *   `frame` (`np.ndarray`): Three-dimensional BGR numpy array representing the current video frame.
    *   `staff_filter` (`StaffFilter`): Uniform color filter class.
    *   `timestamp_ms` (`int`): Current elapsed video duration in milliseconds.
*   **Output**: `tuple[str, bool, bool]`:
    *   `visitor_id` (`str`): Globally unique persistent UUID string (e.g., `'VIS_e98a12bc'`).
    *   `is_new` (`bool`): Flag indicating if this is a newly initialized visitor track session.
    *   `is_staff` (`bool`): Flag indicating if the visitor is classified as uniformed store staff.
*   **Execution Logic**:
    *   If `track_id` is unrecognized: Generates a new `visitor_id` using a UUID hash, evaluates the upper-torso crop with `staff_filter.is_staff()`, initializes track session states, and returns `is_new=True`.
    *   If `track_id` is active: Returns the existing `visitor_id` and cached staff classification, setting `is_new=False`.

##### [SessionTracker.update_zone()](file:///d:/store-intelligence/pipeline/tracker.py#L45-L112)
*   **Purpose**: Tracks spatial movements of active visitor sessions across layout zones and triggers zone events.
*   **Parameters**:
    *   `visitor_id` (`str`): Target visitor session token.
    *   `new_zone` (`str` | `None`): Newly classified zone string (e.g., `'SKINCARE'`) or `None` if in an untracked aisle.
    *   `timestamp_ms` (`int`): Current frame duration timestamp in milliseconds.
    *   `emitter` (`EventEmitter`): Helper class handling event validation and JSONL serialization.
    *   `base_event_data` (`dict`): Base event dictionary structure (store ID, camera ID, confidence, is_staff).
*   **Output**: `list[str]`: An ordered list of event type strings emitted during execution (e.g. `['ZONE_EXIT', 'ZONE_ENTER', 'BILLING_QUEUE_JOIN']`).
*   **Execution Logic**:
    *   If the zone has changed:
        1. Emits a `ZONE_EXIT` event for the previous zone, attaching `dwell_ms` elapsed time.
        2. If exiting `'BILLING_QUEUE'`, triggers a `BILLING_QUEUE_ABANDON` event.
        3. Emits `ZONE_ENTER` for the new zone.
        4. If entering `'BILLING_QUEUE'`, increments the tracked session depth and emits `BILLING_QUEUE_JOIN` with the current queue count.
    *   If the zone is unchanged: Checks if the visitor's duration exceeds `30,000ms` (30 seconds) without having already emitted a `ZONE_DWELL` event, triggering `ZONE_DWELL` if satisfied.

##### [SessionTracker.check_expired_tracks()](file:///d:/store-intelligence/pipeline/tracker.py#L114-L126)
*   **Purpose**: Scans all active tracking IDs and prunes sessions that have fallen out of frame for longer than the grace window.
*   **Parameters**:
    *   `current_time_ms` (`int`): Current video timeline in milliseconds.
    *   `grace_period_ms` (`int`): Allowable threshold before officially declaring session termination.
*   **Output**: `list[tuple[str, bool]]`: A list of tuples containing `(visitor_id, is_staff)` for all deleted tracks.
*   **Execution Logic**:
    *   Iterates through in-memory tracks, evaluating `current_time_ms - track_last_seen_ms`. If the difference exceeds `grace_period_ms`, calls `remove_track()` and aggregates them for an downstream `EXIT` event emission.

##### [SessionTracker.remove_track()](file:///d:/store-intelligence/pipeline/tracker.py#L128-L142)
*   **Purpose**: Safely deletes active tracking logs and caches their exit time for future Re-ID logic.
*   **Parameters**:
    *   `track_id` (`int`): Target CV track ID to prune.
*   **Output**: `tuple[str | None, bool]`: `(visitor_id, is_staff)` of the removed track, or `(None, False)` if not found.

---

### Spatial and Uniform Classification

#### `zone_classifier.py`

##### [ZoneClassifier.get_zone()](file:///d:/store-intelligence/pipeline/zone_classifier.py#L29-L46)
*   **Purpose**: Checks if a visitor is standing inside defined polygon zones.
*   **Parameters**:
    *   `bbox` (`list`): Coordinates `[x1, y1, x2, y2]` of the tracked bounding box.
*   **Output**: `str` | `None`: The matching `zone_id` string (e.g. `'MAKEUP'`), or `None` if they are in an unmapped region.
*   **Execution Logic**:
    *   Calculates the point where the visitor's feet touch the ground (bottom-center coordinate of the box): `center_x = (x1 + x2) / 2`, `bottom_y = y2`.
    *   Constructs a Shapely `Point(center_x, bottom_y)` and performs a polygon intersection check (`poly.contains(point)`) against all active zones defined for this camera in the store layout database.

#### `staff_filter.py`

##### [StaffFilter.is_staff()](file:///d:/store-intelligence/pipeline/staff_filter.py#L11-L41)
*   **Purpose**: Flags whether a tracked bounding box belongs to a store staff member based on uniform colors.
*   **Parameters**:
    *   `frame` (`np.ndarray`): Raw BGR frame image.
    *   `bbox` (`list`): Coordinate boundaries `[x1, y1, x2, y2]`.
*   **Output**: `bool`: Returns `True` if uniform color matching is above threshold, `False` otherwise.
*   **Execution Logic**:
    1. Crops the upper 50% of the bounding box to isolate the person's upper torso (excluding legs).
    2. Converts the cropped image from BGR to the HSV (Hue, Saturation, Value) color space to tolerate illumination shifts.
    3. Runs an HSV mask using lower/upper uniform thresholds (default: blue uniform mask).
    4. Calculates the ratio of matching pixels to the total torso area. If the matching pixels cover more than `20%` of the crop area, returns `True`.

---

### Schema and Event Validation

#### `emit.py`

##### [EventEmitter.emit()](file:///d:/store-intelligence/pipeline/emit.py#L22-L45)
*   **Purpose**: Serializes, validates, and stores individual behavioral events.
*   **Parameters**:
    *   `event_data` (`dict`): Unvalidated event property dictionary.
*   **Output**: `BehavioralEvent` | `None`: The validated Pydantic schema model instance, or `None` if validation fails.
*   **Execution Logic**:
    *   Validates `event_data` against the `BehavioralEvent` Pydantic model (`app/models.py`), automatically generating a UUIDv4 `event_id` if missing.
    *   Appends the validated JSON representation to the local `output/events.jsonl` file.
    *   If an `api_url` was specified, concurrently posts the event payload to the API server.

---

## 2. API Analytics Layer (`app/`)

> [!NOTE]
> All store-specific endpoints (`/metrics`, `/funnel`, `/heatmap`) accept an optional `?date=YYYY-MM-DD` query parameter. When omitted, `get_target_date()` in `database.py` automatically resolves to the most recent calendar day that has event data for that store.

### Database Infrastructure

#### `database.py`

##### [init_db()](file:///d:/store-intelligence/app/database.py#L23-L62)
*   **Purpose**: Creates the local SQLite tables and builds query performance indexes on startup.
*   **Parameters**: None.
*   **Output**: `None`.
*   **Execution Logic**:
    *   Executes SQL scripts creating the `events` table (indexing `store_id`, `visitor_id`, `event_type`, and `timestamp`) and the `pos_transactions` table. This ensures that analytical API calculations run in less than a millisecond.

##### [get_target_date()](file:///d:/store-intelligence/app/database.py)
*   **Purpose**: Resolves the calendar day to use for filtered analytics queries.
*   **Parameters**:
    *   `db`: Active aiosqlite database connection.
    *   `store_id` (`str`): Target store identifier.
    *   `date` (`str | None`): Explicit date string in `YYYY-MM-DD` format, or `None`.
*   **Output**: `str`: A `YYYY-MM-DD` date string. Returns the provided `date` if set, otherwise queries `MAX(date(timestamp))` from the events table for the given store.
*   **Execution Logic**: Allows the API to serve historical CCTV dataset analysis by defaulting to the latest available data day rather than the real calendar today.

---

### Store Listing

#### `metrics.py`

##### [get_stores()](file:///d:/store-intelligence/app/metrics.py#L6-L16)
*   **Purpose**: Returns a deduplicated list of all store IDs present in the database.
*   **Endpoint**: `GET /stores`
*   **Parameters**: None.
*   **Output**: `dict`:
    ```json
    { "stores": ["ST1008", "STORE_BLR_002"] }
    ```
*   **Execution Logic**: Performs a `UNION` query across the `events` and `pos_transactions` tables to return all unique `store_id` values. Used by the dashboard to dynamically populate the store selector dropdown.

---

### Ingestion and KPIs

#### `ingestion.py`

##### [ingest_events()](file:///d:/store-intelligence/app/ingestion.py#L9-L51)
*   **Purpose**: Accepts batch uploads of behavioral events.
*   **Endpoint**: `POST /events/ingest`
*   **Parameters**:
    *   `events` (`List[BehavioralEvent]`): A list containing up to 500 validated Pydantic event payloads.
*   **Output**: `dict`: JSON representation containing accepted counts, rejected counts, and parsing errors.
*   **Execution Logic**:
    *   Iterates through events and executes an `INSERT OR IGNORE` SQLite statement. If the `event_id` already exists in the database, the record is discarded without error, guaranteeing **strict API idempotency**.

#### `metrics.py`

##### [get_metrics()](file:///d:/store-intelligence/app/metrics.py#L18-L87)
*   **Purpose**: Aggregates raw event records into high-level retail metrics for a target calendar day.
*   **Endpoint**: `GET /stores/{store_id}/metrics`
*   **Parameters**:
    *   `store_id` (`str`): Target store identifier.
    *   `date` (`str`, optional): Filter to a specific `YYYY-MM-DD` date. Defaults to the latest available day.
*   **Output**: `dict`: Aggregated store metrics:
    ```json
    {
      "unique_visitors": 142,
      "conversion_rate": 0.3245,
      "avg_dwell_per_zone": { "SKINCARE": 48200.0, "MAKEUP": 65000.0 },
      "queue_depth": 3,
      "abandonment_rate": 0.125
    }
    ```
*   **Execution Logic**:
    1.  *Unique Visitors*: Distinct count on `visitor_id` for customer `ENTRY` events on target date.
    2.  *Conversion Rate*: Count of POS transactions on target date ÷ unique visitors.
    3.  *Avg Dwell*: Groups `ZONE_DWELL` and `ZONE_EXIT` events by `zone_id`, returns average `dwell_ms`.
    4.  *Queue Depth*: Latest `queue_depth` value from `BILLING_QUEUE_JOIN` events.
    5.  *Abandonment Rate*: `BILLING_QUEUE_ABANDON` ÷ `BILLING_QUEUE_JOIN` on target date.

---

### Funnels, Heatmaps, and Anomalies

#### `funnel.py`

##### [get_funnel()](file:///d:/store-intelligence/app/funnel.py#L6-L60)
*   **Purpose**: Evaluates store traffic drop-offs across a session-based purchase funnel.
*   **Endpoint**: `GET /stores/{store_id}/funnel`
*   **Parameters**:
    *   `store_id` (`str`): Target store identifier.
*   **Output**: `dict`: Conversions and drop-off metrics per funnel stage:
    ```json
    {
      "funnel": [
        { "stage": "Entry", "count": 100, "drop_off_pct": 0.0 },
        { "stage": "Zone Visit", "count": 80, "drop_off_pct": 20.0 },
        { "stage": "Billing Queue", "count": 40, "drop_off_pct": 50.0 },
        { "stage": "Purchase", "count": 20, "drop_off_pct": 50.0 }
      ]
    }
    ```

#### `heatmap.py`

##### [get_heatmap()](file:///d:/store-intelligence/app/heatmap.py#L6-L47)
*   **Purpose**: Renders spatial customer density scores, average zone dwell times, and total session count.
*   **Endpoint**: `GET /stores/{store_id}/heatmap`
*   **Parameters**:
    *   `store_id` (`str`): Target store identifier.
    *   `date` (`str`, optional): Filter to a specific `YYYY-MM-DD` date. Defaults to the latest available day.
*   **Output**: `dict`:
    ```json
    {
      "data_confidence": true,
      "total_sessions": 87,
      "zones": [
        { "zone_id": "SKINCARE", "frequency": 54, "normalized_score": 100, "avg_dwell_ms": 48200.0 },
        { "zone_id": "MAKEUP",   "frequency": 31, "normalized_score": 57,  "avg_dwell_ms": 65000.0 }
      ]
    }
    ```
*   **Field Descriptions**:
    *   `total_sessions` — Distinct non-staff visitor count. Used as the **Total Sessions KPI** in the dashboard.
    *   `normalized_score` — Zone frequency scaled 0–100 relative to the highest-frequency zone.
    *   `data_confidence` — `true` when `total_sessions ≥ 20`.
    *   `frequency` — Raw visit event count for the zone on target date.
    *   `avg_dwell_ms` — Average milliseconds spent by visitors in the zone.

#### `anomalies.py`

##### [get_anomalies()](file:///d:/store-intelligence/app/anomalies.py#L7-L88)
*   **Purpose**: Scans active SQL records for anomalies that require operational attention.
*   **Endpoint**: `GET /stores/{store_id}/anomalies`
*   **Parameters**:
    *   `store_id` (`str`): Target store identifier.
*   **Output**: `dict` — Each anomaly object contains `type`, `severity`, `description`, and `suggested_action`:
    ```json
    {
      "anomalies": [
        {
          "type": "BILLING_QUEUE_SPIKE",
          "severity": "WARN",
          "description": "Queue depth is 7, higher than average.",
          "suggested_action": "Deploy additional staff to billing counter."
        }
      ]
    }
    ```
*   **Anomaly Types**:
    *   `BILLING_QUEUE_SPIKE` (`WARN`) — Queue depth exceeds 5 shoppers.
    *   `DEAD_ZONE` (`WARN`) — No customer visits to a zone in over 30 minutes.
    *   `CONVERSION_DROP` (`INFO`) — Conversion rate tracking below expected average.
*   **Time Resolution**: Uses the database's `MAX(timestamp)` to determine simulated "now" for historical datasets. Falls back to real system time for live feeds.

#### `health.py`

##### [get_health()](file:///d:/store-intelligence/app/health.py#L7-L34)
*   **Purpose**: Returns the overall system health status and active feed warnings.
*   **Endpoint**: `GET /health`
*   **Parameters**: None.
*   **Output**: `dict`:
    ```json
    {
      "status": "ok",
      "database": "connected",
      "warnings": [
        "STALE_FEED: Store STORE_BLR_002 lag is 4450.9 minutes."
      ]
    }
    ```
*   **Field Descriptions**:
    *   `status` — `"ok"` if the database is reachable; `"error"` with the exception string otherwise.
    *   `database` — `"connected"` or the error string from the exception.
    *   `warnings` — A list of `STALE_FEED` strings for stores whose last ingested event is between 10 minutes and 30 days old. Feeds older than 30 days are treated as historical review datasets and excluded from warnings.
*   **Dashboard Behavior**: The Health Banner panel in the dashboard is only rendered when `warnings` is non-empty or `status ≠ "ok"`.

---

## 3. UI Dashboard Layer (`dashboard/`)

The dashboard is served as a static file mount at `/dashboard/` by FastAPI. It is a single-page application written in Vanilla JavaScript that polls all API endpoints every 5 seconds.

### `app.js` — Function Reference

#### [fetchAvailableStores()](file:///d:/store-intelligence/dashboard/app.js)
*   **Purpose**: Populates the store selector dropdown from the API.
*   **Calls**: `GET /stores`
*   **Execution Logic**: Fetches the stores list, clears and re-renders the `<select>` options, and sets `activeStoreId` to the first available store if the current selection is no longer valid.

#### [initializeCharts()](file:///d:/store-intelligence/dashboard/app.js)
*   **Purpose**: Creates and configures both Chart.js instances on page load.
*   **Charts Created**:
    *   `dwellChartInstance` — Bar chart on `<canvas id="dwellChart">` for average dwell seconds per zone.
    *   `funnelDoughnutInstance` — Doughnut chart on `<canvas id="funnelDoughnutChart">` for funnel stage visitor distribution.

#### [fetchDashboardData()](file:///d:/store-intelligence/dashboard/app.js)
*   **Purpose**: Main data fetch loop. Calls all 5 store-specific endpoints and the health endpoint concurrently and routes responses to their respective render functions.
*   **Calls** (all in parallel via `Promise.all`):
    *   `GET /stores/{id}/metrics?date=...`
    *   `GET /stores/{id}/funnel?date=...`
    *   `GET /stores/{id}/heatmap?date=...`
    *   `GET /stores/{id}/anomalies`
    *   `GET /health`
*   **Execution Logic**: Guards against concurrent calls with `isRefreshing` flag. Triggers sync spinner animation. On failure, calls `updateStatusBar(false, ...)` and sets pulse dot red.

#### [updateStatusBar(isOnline, message)](file:///d:/store-intelligence/dashboard/app.js)
*   **Purpose**: Updates the sticky top status bar and pulse dot color.
*   **Parameters**: `isOnline` (`bool`), `message` (`str`).
*   **Behavior**: Hides the bar (`height: 0`) when online; shows red banner with retry countdown when offline.

#### [updateHealthPanel(health)](file:///d:/store-intelligence/dashboard/app.js)
*   **Purpose**: Renders or hides the system health warning banner using data from `GET /health`.
*   **Behavior**: The panel is hidden when `status === "ok"` and `warnings.length === 0`. Otherwise it renders DB status badge, service status badge, and each warning string.

#### [updateMetricsCards(metrics, funnel, heatmap)](file:///d:/store-intelligence/dashboard/app.js)
*   **Purpose**: Animates all 6 KPI card values using data from three different endpoints.
*   **Data Mapping**:
    *   `kpi-visitors` ← `metrics.unique_visitors`
    *   `kpi-sessions` ← `heatmap.total_sessions`
    *   `kpi-transactions` ← `funnel.funnel["Purchase"].count`
    *   `kpi-conversion` ← `metrics.conversion_rate × 100`
    *   `kpi-queue` ← `metrics.queue_depth`
    *   `kpi-abandon` ← `metrics.abandonment_rate × 100`

#### [updateFunnel(funnelData)](file:///d:/store-intelligence/dashboard/app.js)
*   **Purpose**: Renders horizontal funnel bar rows from `GET /funnel`.
*   **Behavior**: Each row shows stage name, a proportional colored bar, count label, and drop-off percentage. Rows with `drop_off_pct > 60` receive a warning color class.

#### [updateFunnelDoughnut(funnelData)](file:///d:/store-intelligence/dashboard/app.js)
*   **Purpose**: Updates the Chart.js doughnut instance and custom legend from `GET /funnel`.
*   **Behavior**: Maps stage names and visitor counts into the doughnut dataset. Renders a custom HTML legend with colored dots and visitor counts.

#### [updateHeatmap(heatmapData)](file:///d:/store-intelligence/dashboard/app.js)
*   **Purpose**: Renders the zone density heatmap from `GET /heatmap`.
*   **Behavior**: Zones are sorted by `normalized_score` descending and rendered with rank badge, zone name, visit frequency chip, avg dwell chip, and a color-gradient progress bar (blue at rank 1, progressing toward red as rank increases).
*   **Also renders**: The `total_sessions` label and `data_confidence` badge.

#### [updateDwellChart(metrics)](file:///d:/store-intelligence/dashboard/app.js)
*   **Purpose**: Updates the dwell time bar chart from `metrics.avg_dwell_per_zone`.
*   **Behavior**: Converts milliseconds to seconds. Colors each bar using a heat gradient: bars with higher dwell time shift from blue toward red using HSL interpolation.

#### [updateAnomalies(anomaliesData)](file:///d:/store-intelligence/dashboard/app.js)
*   **Purpose**: Renders the anomalies list from `GET /anomalies`.
*   **Behavior**: Sorts anomalies by severity (`CRITICAL → WARN → INFO`). Each item renders with a severity-colored left border, icon, severity chip badge, description, and suggested action. Badge shows `N Alerts` or `0 Alerts` in green.

#### [animateValue(id, targetVal)](file:///d:/store-intelligence/dashboard/app.js) / [animatePercentage(id, targetVal)](file:///d:/store-intelligence/dashboard/app.js)
*   **Purpose**: Smoothly animates numeric counter transitions on KPI cards.
*   **Algorithm**: Ease-out quadratic over 800ms using `requestAnimationFrame`.

---

## 4. Operations Manual — How to Run the Project

Follow these steps to run the end-to-end pipeline on your system.

### Phase 1: Environment Setup

Ensure you have your virtual environment activated and all necessary package dependencies installed.

```powershell
# 1. Navigate to the repository root directory
cd d:\store-intelligence

# 2. Activate the virtual environment
.venv\Scripts\activate

# 3. Verify dependencies are installed
pip install -r requirements.txt
```

---

### Phase 2: Run the Automated Video Processing Pipeline

We have created an automation runner, [run_pipeline.py](file:///d:/store-intelligence/pipeline/run_pipeline.py), that loops over all 5 raw clips in `CCTV Footage/` (CAM 1 to 5), applies YOLOv8 + ByteTrack tracking, maps visitors to zones, and seeds the SQLite database (`store_intelligence.db`) with the results.

```powershell
# Run the pipeline (configured at 0.5 FPS for fast verification)
python pipeline/run_pipeline.py
```

> [!TIP]
> *To adjust processing speeds:* Open `pipeline/run_pipeline.py` and increase `target_fps` (e.g. to `2.0` or `5.0`) for higher tracking fidelity, or set it to `None` to process every single frame.

---

### Phase 3: Start the REST API Service

Once the database has been seeded with events, launch the FastAPI server using Uvicorn.

```powershell
# Start the Uvicorn API server on local port 8000
.venv\Scripts\uvicorn app.main:app --reload --port 8000
```

#### Verifying API Endpoints

| URL | What to Expect |
|-----|----------------|
| `http://localhost:8000/docs` | Interactive Swagger UI for all endpoints |
| `http://localhost:8000/dashboard/` | Live APEX Intelligence dashboard |
| `http://localhost:8000/stores` | JSON list of all store IDs |
| `http://localhost:8000/stores/ST1008/metrics` | Today's aggregated KPIs |
| `http://localhost:8000/stores/ST1008/funnel` | Conversion funnel drop-offs |
| `http://localhost:8000/stores/ST1008/heatmap` | Zone density + total sessions |
| `http://localhost:8000/stores/ST1008/anomalies` | Active store alerts |
| `http://localhost:8000/health` | System health + stale feed warnings |

> [!TIP]
> All store analytics endpoints support date filtering: `http://localhost:8000/stores/ST1008/metrics?date=2026-05-29`

---

### Phase 4: Execute the Test Suite

To verify that the codebase remains fully correct and passes all checks during future updates, run the automated test suite.

```powershell
# Run all unit and integration tests with verbose output
python -m pytest -v
```
