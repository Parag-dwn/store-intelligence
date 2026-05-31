# PROMPT: Create a script to seed the SQLite database with the generated events from output/events.jsonl.
# CHANGES MADE: Created scripts/seed_events.py which parses output/events.jsonl and bulk inserts the events into the SQLite database using the application's database session logic.

import json
import asyncio
from pathlib import Path
import sys

# Ensure we can import app modules
sys.path.append(str(Path(__file__).parent.parent))
from app.database import get_db, init_db

async def seed_events():
    events_path = Path("output/events.jsonl")
    if not events_path.exists():
        print(f"Error: {events_path} not found. Please run the pipeline detect script first.")
        return

    print("Initializing database...")
    await init_db()

    print(f"Reading events from {events_path}...")
    events = []
    with open(events_path, "r") as f:
        for line in f:
            if line.strip():
                events.append(json.loads(line))

    if not events:
        print("No events found in file.")
        return

    print(f"Inserting {len(events)} events into the database...")
    inserted = 0
    async with await get_db() as db:
        for event in events:
            # Handle nested metadata if present
            meta = event.get("metadata", {})
            queue_depth = meta.get("queue_depth")
            sku_zone = meta.get("sku_zone")
            session_seq = meta.get("session_seq")

            try:
                await db.execute("""
                    INSERT OR IGNORE INTO events 
                    (event_id, store_id, camera_id, visitor_id, event_type, timestamp, zone_id, dwell_ms, is_staff, confidence, queue_depth, sku_zone, session_seq)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    event.get("event_id"),
                    event.get("store_id"),
                    event.get("camera_id"),
                    event.get("visitor_id"),
                    event.get("event_type"),
                    event.get("timestamp"),
                    event.get("zone_id"),
                    event.get("dwell_ms", 0),
                    event.get("is_staff", False),
                    event.get("confidence", 1.0),
                    queue_depth,
                    sku_zone,
                    session_seq
                ))
                inserted += 1
            except Exception as e:
                print(f"Failed to insert event {event.get('event_id')}: {e}")

        await db.commit()
    print(f"Successfully seeded {inserted} events into the database!")

if __name__ == "__main__":
    asyncio.run(seed_events())
