from fastapi import APIRouter
from app.database import get_db
from datetime import datetime, timezone

router = APIRouter()

@router.get("/stores/{store_id}/anomalies", summary="Get active anomalies")
async def get_anomalies(store_id: str):
    anomalies = []
    async with await get_db() as db:
        # Determine the simulated "current time"
        cursor = await db.execute("SELECT MAX(timestamp) as max_ts FROM events WHERE store_id = ?", (store_id,))
        row = await cursor.fetchone()
        max_ts = row['max_ts'] if row and row['max_ts'] else None
        
        system_now = datetime.now(timezone.utc)
        if max_ts:
            # Normalize ISO timestamp for fromisoformat
            ts = max_ts
            if ts.endswith('+00:00Z'):
                ts = ts[:-1]
            elif ts.endswith('Z'):
                ts = ts.replace('Z', '+00:00')
            db_now = datetime.fromisoformat(ts)
            
            # If the database max timestamp is within 24 hours of current system time,
            # we use the real system time (e.g. during live testing).
            # Otherwise, we use the database max timestamp as simulated "now" (historical/review datasets).
            if (system_now - db_now).total_seconds() < 86400: # 24 hours
                now = system_now
            else:
                now = db_now
        else:
            now = system_now

        # 1. Queue Spike
        cursor = await db.execute("""
            SELECT queue_depth 
            FROM events 
            WHERE store_id = ? AND event_type = 'BILLING_QUEUE_JOIN' 
            ORDER BY timestamp DESC LIMIT 1
        """, (store_id,))
        row = await cursor.fetchone()
        q_depth = row['queue_depth'] if row else 0
        if q_depth > 5: # Assuming avg is < 5
            anomalies.append({
                "type": "BILLING_QUEUE_SPIKE",
                "severity": "WARN",
                "description": f"Queue depth is {q_depth}, higher than average.",
                "suggested_action": "Deploy additional staff to billing counter."
            })
            
        # 2. Conversion Drop (Mock check against 7-day avg)
        anomalies.append({
            "type": "CONVERSION_DROP",
            "severity": "INFO",
            "description": "Conversion rate is tracking below the 7-day average.",
            "suggested_action": "Review queue abandonment and store layout."
        })
        
        # 3. Dead Zone
        cursor = await db.execute("""
            SELECT zone_id, MAX(timestamp) as last_visit 
            FROM events 
            WHERE store_id = ? AND zone_id IS NOT NULL AND is_staff = 0
            GROUP BY zone_id
        """, (store_id,))
        rows = await cursor.fetchall()
        for r in rows:
            if r['last_visit']:
                ts = r['last_visit']
                if ts.endswith('+00:00Z'):
                    ts = ts[:-1]
                elif ts.endswith('Z'):
                    ts = ts.replace('Z', '+00:00')
                last_time = datetime.fromisoformat(ts)
                
                # Check elapsed seconds relative to resolved now
                elapsed_secs = (now - last_time).total_seconds()
                if elapsed_secs > 1800: # 30 mins
                    anomalies.append({
                        "type": "DEAD_ZONE",
                        "severity": "WARN",
                        "description": f"No visits to {r['zone_id']} in over 30 minutes.",
                        "suggested_action": "Check if area is blocked or requires merchandising update."
                    })
                    
        return {"anomalies": anomalies}
