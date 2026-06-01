# pyrefly: ignore [missing-import]
from fastapi import APIRouter, HTTPException, Depends
from typing import List
import sqlite3
from app.models import BehavioralEvent
from app.database import get_db

router = APIRouter()

@router.post("/events/ingest", summary="Ingest batch of behavioral events")
async def ingest_events(events: List[BehavioralEvent]):
    if len(events) > 500:
        raise HTTPException(status_code=400, detail="Batch size exceeds maximum of 500 events")

    accepted = 0
    errors = []

    async with await get_db() as db:
        for event in events:
            try:
                # Use INSERT OR IGNORE to guarantee idempotency by event_id
                cursor = await db.execute("""
                    INSERT OR IGNORE INTO events 
                    (event_id, store_id, camera_id, visitor_id, event_type, timestamp, zone_id, dwell_ms, is_staff, confidence, queue_depth, sku_zone, session_seq)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    event.event_id,
                    event.store_id,
                    event.camera_id,
                    event.visitor_id,
                    event.event_type,
                    event.timestamp,
                    event.zone_id,
                    event.dwell_ms,
                    event.is_staff,
                    event.confidence,
                    event.metadata.queue_depth,
                    event.metadata.sku_zone,
                    event.metadata.session_seq
                ))
                if cursor.rowcount > 0:
                    accepted += 1
            except Exception as e:
                errors.append({"event_id": event.event_id, "error": str(e)})

        await db.commit()

    return {
        "accepted": accepted,
        "rejected_or_duplicate": len(events) - accepted,
        "errors": errors
    }
