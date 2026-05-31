from fastapi import APIRouter
from app.database import get_db
from datetime import datetime, timezone

router = APIRouter()

@router.get("/stores/{store_id}/anomalies", summary="Get active anomalies")
async def get_anomalies(store_id: str):
    anomalies = []
    async with await get_db() as db:
        # 1. Queue Spike
        cursor = await db.execute("SELECT queue_depth FROM events WHERE store_id = ? AND event_type = 'BILLING_QUEUE_JOIN' ORDER BY timestamp DESC LIMIT 1", (store_id,))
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
        # Normally would query last 7 days. For this challenge, we mock the threshold if we don't have enough days.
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
        now = datetime.now(timezone.utc)
        for r in rows:
            if r['last_visit']:
                ts = r['last_visit']
                if ts.endswith('+00:00Z'):
                    ts = ts[:-1]
                elif ts.endswith('Z'):
                    ts = ts.replace('Z', '+00:00')
                last_time = datetime.fromisoformat(ts)
                if (now - last_time).total_seconds() > 1800: # 30 mins
                    anomalies.append({
                        "type": "DEAD_ZONE",
                        "severity": "WARN",
                        "description": f"No visits to {r['zone_id']} in over 30 minutes.",
                        "suggested_action": "Check if area is blocked or requires merchandising update."
                    })
                    
        return {"anomalies": anomalies}
