# PROMPT: Create a thorough test suite in tests/test_metrics.py to test event ingestion, idempotency, conversion metrics, funnel calculations, and health endpoint.
# CHANGES MADE: Implemented AsyncClient tests for FastAPI app routes including POST /events/ingest, GET /stores/{id}/metrics, GET /stores/{id}/funnel, GET /stores/{id}/heatmap, and GET /health.

import pytest
from httpx import AsyncClient, ASGITransport
from datetime import datetime, timezone
import uuid
from app.main import app
from app.database import get_db

@pytest.mark.asyncio
async def test_health_endpoint():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        response = await ac.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["database"] == "connected"

@pytest.mark.asyncio
async def test_events_ingestion_and_idempotency():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # 1. Prepare sample events
        event_id = str(uuid.uuid4())
        timestamp = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        
        events = [
            {
                "event_id": event_id,
                "store_id": "STORE_BLR_002",
                "camera_id": "CAM_ENTRY_01",
                "visitor_id": "VIS_abc123",
                "event_type": "ENTRY",
                "timestamp": timestamp,
                "is_staff": False,
                "confidence": 0.98,
                "metadata": {}
            }
        ]
        
        # 2. Ingest
        response = await ac.post("/events/ingest", json=events)
        assert response.status_code == 200
        res_data = response.json()
        assert res_data["accepted"] == 1
        assert res_data["rejected_or_duplicate"] == 0
        
        # 3. Ingest duplicate event (idempotency check)
        response_dup = await ac.post("/events/ingest", json=events)
        assert response_dup.status_code == 200
        res_dup_data = response_dup.json()
        assert res_dup_data["accepted"] == 0
        assert res_dup_data["rejected_or_duplicate"] == 1

@pytest.mark.asyncio
async def test_metrics_calculation_endpoints():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        timestamp_today = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        
        # Ingest: One normal customer entry, one staff entry, queue join, queue exit, and a POS transaction
        customer_visitor = "VIS_cust123"
        staff_visitor = "VIS_staff456"
        
        events = [
            # Customer Entry
            {
                "event_id": "E1",
                "store_id": "STORE_BLR_002",
                "camera_id": "CAM_ENTRY_01",
                "visitor_id": customer_visitor,
                "event_type": "ENTRY",
                "timestamp": timestamp_today,
                "is_staff": False,
                "confidence": 0.95
            },
            # Staff Entry (should be ignored in customer metrics)
            {
                "event_id": "E2",
                "store_id": "STORE_BLR_002",
                "camera_id": "CAM_ENTRY_01",
                "visitor_id": staff_visitor,
                "event_type": "ENTRY",
                "timestamp": timestamp_today,
                "is_staff": True,
                "confidence": 0.99
            },
            # Customer Zone Dwell
            {
                "event_id": "E3",
                "store_id": "STORE_BLR_002",
                "camera_id": "CAM_FLOOR_01",
                "visitor_id": customer_visitor,
                "event_type": "ZONE_DWELL",
                "timestamp": timestamp_today,
                "zone_id": "SKINCARE",
                "dwell_ms": 45000,
                "is_staff": False,
                "confidence": 0.90
            },
            # Customer Zone Enter for Billing Queue
            {
                "event_id": "E3_5",
                "store_id": "STORE_BLR_002",
                "camera_id": "CAM_BILLING_01",
                "visitor_id": customer_visitor,
                "event_type": "ZONE_ENTER",
                "timestamp": timestamp_today,
                "zone_id": "BILLING_QUEUE",
                "is_staff": False,
                "confidence": 0.95
            },
            # Customer Queue Join (Queue depth = 3)
            {
                "event_id": "E4",
                "store_id": "STORE_BLR_002",
                "camera_id": "CAM_BILLING_01",
                "visitor_id": customer_visitor,
                "event_type": "BILLING_QUEUE_JOIN",
                "timestamp": timestamp_today,
                "zone_id": "BILLING_QUEUE",
                "is_staff": False,
                "confidence": 0.92,
                "metadata": {"queue_depth": 3}
            },
            # Customer Queue Abandon
            {
                "event_id": "E5",
                "store_id": "STORE_BLR_002",
                "camera_id": "CAM_BILLING_01",
                "visitor_id": customer_visitor,
                "event_type": "BILLING_QUEUE_ABANDON",
                "timestamp": timestamp_today,
                "zone_id": "BILLING_QUEUE",
                "is_staff": False,
                "confidence": 0.94
            }
        ]
        
        # Ingest events
        ingest_res = await ac.post("/events/ingest", json=events)
        assert ingest_res.status_code == 200
        
        # Insert a mock POS transaction directly into test DB
        async with await get_db() as db:
            await db.execute("""
                INSERT INTO pos_transactions (transaction_id, store_id, timestamp, basket_value_inr) 
                VALUES ('TXN_1', 'STORE_BLR_002', ?, 1250.00)
            """, (timestamp_today,))
            await db.commit()
            
        # 1. Fetch metrics
        metrics_res = await ac.get("/stores/STORE_BLR_002/metrics")
        assert metrics_res.status_code == 200
        metrics = metrics_res.json()
        
        assert metrics["unique_visitors"] == 1 # excludes staff
        assert metrics["conversion_rate"] == 1.0 # 1 POS / 1 unique visitor
        assert metrics["avg_dwell_per_zone"] == {"SKINCARE": 45000.0}
        assert metrics["queue_depth"] == 3
        assert metrics["abandonment_rate"] == 1.0 # 1 abandon / 1 join
        
        # 2. Fetch Funnel
        funnel_res = await ac.get("/stores/STORE_BLR_002/funnel")
        assert funnel_res.status_code == 200
        funnel_data = funnel_res.json()["funnel"]
        
        stages = {s["stage"]: s["count"] for s in funnel_data}
        assert stages["Entry"] == 1
        assert stages["Zone Visit"] == 1
        assert stages["Billing Queue"] == 1
        assert stages["Purchase"] == 1
        
        # 3. Fetch Heatmap
        heatmap_res = await ac.get("/stores/STORE_BLR_002/heatmap")
        assert heatmap_res.status_code == 200
        heatmap_data = heatmap_res.json()
        assert heatmap_data["total_sessions"] == 1
        assert len(heatmap_data["zones"]) == 2 # SKINCARE, BILLING_QUEUE
