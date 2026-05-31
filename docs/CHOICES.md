# Architectural Choices — Store Intelligence Pipeline

This document details the primary technical choices made during the architectural design and implementation of the Store Intelligence Pipeline.

## 1. Detection and Tracking Model: YOLOv8n with ByteTrack

### Context
We need to process multiple 20-minute CCTV video feeds (`CAM 1` through `CAM 5`) and detect individual human visitors, tracking their trajectories across frames to calculate zone dwell times, entries, and exits.

### Choices Considered
*   **YOLOv8n (Nano)**: The smallest pre-trained object detection model in the YOLOv8 series (approx. 3.2M parameters).
*   **YOLOv8s (Small)**: A slightly larger model (approx. 11.2M parameters) offering higher precision but higher computational latency.
*   **Haar Cascades / HOG + Linear SVM**: Classic computer vision approaches. Very fast but extremely fragile to occlusions, lighting shifts, and perspective changes in store angles.

### Rationale
We selected **YOLOv8n** coupled with the **ByteTrack** tracking algorithm:
1.  **CPU Suitability**: Since running large neural networks on CPU can bottleneck processing, YOLOv8n is extremely fast. When processed at a sampled 5 FPS (adequate for retail dwell analytics), it allows sequential video processing to execute efficiently without a high-end dedicated GPU.
2.  **Tracking Integrity via ByteTrack**: Standard tracking relies purely on high-confidence detections. ByteTrack stands out by associating almost every detection box (including low-confidence ones that are partially occluded) by leveraging bounding box overlap (IoU) with historic tracks. This significantly reduces track fragmentation (id-switches) when customers walk behind product displays or get close to other shoppers.
3.  **COCO Pre-training**: The pre-trained person class (Class 0) in COCO is highly robust, eliminating the need to train a custom model from scratch.

---

## 2. Event Schema: Flat Event Stream (JSON Lines)

### Context
We need a robust way to transmit data between the computer vision detection layer and the database ingestion API. The pipeline must scale to thousands of events per day.

### Choices Considered
*   **Nested Session Schema**: Accumulating all visitor actions into a single large session document that is updated incrementally.
*   **Flat Event Stream (JSONL)**: Emitting self-contained, lightweight event objects to a JSON Lines file.

### Rationale
We chose a **Flat Event Stream (JSON Lines)** validated by Pydantic models:
1.  **Decoupling**: The video pipeline is entirely decoupled from the analytics layer. It doesn't need to maintain long-term persistent database state; it simply detects local physical state transitions (e.g. crossing a line or lingering in a polygon) and emits an event.
2.  **Streaming & Buffering**: If the API goes offline, events are buffered in the `output/events.jsonl` file. Once the API is back, a simple cursor can read the file and replay/post the events.
3.  **Idempotency & Auditing**: Each event has a unique `event_id` (UUIDv4). The FastAPI ingestion layer uses SQL `INSERT OR IGNORE` based on the `event_id` primary key, ensuring that if a batch is sent twice (e.g., due to network retries), no duplicate metrics are calculated.

---

## 3. Database: SQLite with `aiosqlite`

### Context
The REST API needs to store ingested events and transaction data to serve aggregate metrics (unique visitor counts, conversion funnels, heatmaps, and active store anomalies).

### Choices Considered
*   **PostgreSQL**: A fully-featured relational database. Highly scalable, but requires a separate running background process, configuration, and environment setup.
*   **SQLite with Async Wrapper (`aiosqlite`)**: A serverless, self-contained SQL database stored in a single local file (`store_intelligence.db`).

### Rationale
We chose **SQLite with `aiosqlite`**:
1.  **Zero-Infrastructure Setup**: It runs completely out-of-the-box on the user's system and inside standard Docker containers without requiring complex setup, database creation scripts, or password configuration.
2.  **Asynchronous High-Throughput**: By using `aiosqlite`, FastAPI endpoints can run database queries asynchronously without blocking the Uvicorn event loop. This ensures high-concurrency ingestion and rapid API responses.
3.  **Structured Querying & Indexes**: Calculating conversion rates and funnels involves complex multi-stage analytical queries (correlating events with POS transactions by timestamp and store id). SQL handles these aggregations naturally. We created custom indexes on `(store_id, timestamp)`, `(visitor_id)`, and `(event_type)` to keep query times sub-millisecond even with hundreds of thousands of events.
