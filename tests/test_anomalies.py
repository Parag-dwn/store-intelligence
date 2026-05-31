# PROMPT: Create a thorough test suite in tests/test_anomalies.py to test active anomalies detection including BILLING_QUEUE_SPIKE, DEAD_ZONE, and CONVERSION_DROP.
# CHANGES MADE: Implemented AsyncClient tests for FastAPI anomalies route checking queue spikes (> 5 depth) and dead zones (no visits in > 30 minutes).

import pytest
from httpx import AsyncClient, ASGITransport
from datetime import datetime, timezone, timedelta
from app.main import app
from app.database import get_db

@pytest.mark.asyncio
async def test_anomalies_no_anomalies_basic():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Fetch anomalies for store with no data or low queue depth
        response = await ac.get("/stores/STORE_BLR_002/anomalies")
        assert response.status_code == 200
        data = response.json()
        # Should have at least CONVERSION_DROP (which is default INFO check in the code)
        anomalies = data["anomalies"]
        types = [a["type"] for a in anomalies]
        assert "CONVERSION_DROP" in types
        assert "BILLING_QUEUE_SPIKE" not in types
        assert "DEAD_ZONE" not in types

@pytest.mark.asyncio
async def test_anomalies_billing_queue_spike():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        timestamp_now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        
        # Ingest an event with high queue depth
        events = [
            {
                "event_id": "EA_1",
                "store_id": "STORE_BLR_002",
                "camera_id": "CAM_BILLING_01",
                "visitor_id": "VIS_spike1",
                "event_type": "BILLING_QUEUE_JOIN",
                "timestamp": timestamp_now,
                "zone_id": "BILLING_QUEUE",
                "is_staff": False,
                "confidence": 0.99,
                "metadata": {"queue_depth": 8} # > 5 threshold
            }
        ]
        
        ingest_res = await ac.post("/events/ingest", json=events)
        assert ingest_res.status_code == 200
        
        # Fetch anomalies
        response = await ac.get("/stores/STORE_BLR_002/anomalies")
        assert response.status_code == 200
        data = response.json()
        anomalies = data["anomalies"]
        types = [a["type"] for a in anomalies]
        assert "BILLING_QUEUE_SPIKE" in types
        
        # Verify anomaly structure
        spike_anomaly = [a for a in anomalies if a["type"] == "BILLING_QUEUE_SPIKE"][0]
        assert spike_anomaly["severity"] == "WARN"
        assert "Deploy additional staff" in spike_anomaly["suggested_action"]

@pytest.mark.asyncio
async def test_anomalies_dead_zone():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        # Zone visited 45 minutes ago
        time_45_min_ago = (datetime.now(timezone.utc) - timedelta(minutes=45)).isoformat().replace("+00:00", "Z")
        
        events = [
            {
                "event_id": "EA_2",
                "store_id": "STORE_BLR_002",
                "camera_id": "CAM_FLOOR_01",
                "visitor_id": "VIS_dead1",
                "event_type": "ZONE_ENTER",
                "timestamp": time_45_min_ago,
                "zone_id": "HAIRCARE",
                "is_staff": False,
                "confidence": 0.95
            }
        ]
        
        ingest_res = await ac.post("/events/ingest", json=events)
        assert ingest_res.status_code == 200
        
        # Fetch anomalies
        response = await ac.get("/stores/STORE_BLR_002/anomalies")
        assert response.status_code == 200
        data = response.json()
        anomalies = data["anomalies"]
        types = [a["type"] for a in anomalies]
        assert "DEAD_ZONE" in types
        
        # Verify structure
        dead_anomaly = [a for a in anomalies if a["type"] == "DEAD_ZONE"][0]
        assert dead_anomaly["severity"] == "WARN"
        assert "HAIRCARE" in dead_anomaly["description"]
