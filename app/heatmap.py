from fastapi import APIRouter
from app.database import get_db, get_target_date

router = APIRouter()

@router.get("/stores/{store_id}/heatmap", summary="Get zone heatmap data")
async def get_heatmap(store_id: str, date: str = None):
    async with await get_db() as db:
        # Resolve dynamic target date
        target_date = await get_target_date(db, store_id, date)

        # Check sessions count for data_confidence
        cursor = await db.execute("""
            SELECT COUNT(DISTINCT visitor_id) as s_count 
            FROM events 
            WHERE store_id = ? AND is_staff = 0 AND date(timestamp) = ?
        """, (store_id, target_date))
        row = await cursor.fetchone()
        sessions = row['s_count'] if row else 0
        data_confidence = sessions >= 20

        # Zone frequency + avg dwell
        cursor = await db.execute("""
            SELECT zone_id, COUNT(*) as freq, AVG(dwell_ms) as avg_dwell 
            FROM events 
            WHERE store_id = ? AND event_type IN ('ZONE_DWELL', 'ZONE_ENTER') AND zone_id IS NOT NULL 
            AND is_staff = 0 AND date(timestamp) = ?
            GROUP BY zone_id
        """, (store_id, target_date))
        rows = await cursor.fetchall()
        
        zones = []
        max_freq = max([r['freq'] for r in rows]) if rows else 1
        
        for r in rows:
            zones.append({
                "zone_id": r['zone_id'],
                "frequency": r['freq'],
                "normalized_score": round((r['freq'] / max_freq) * 100),
                "avg_dwell_ms": round(r['avg_dwell'], 2) if r['avg_dwell'] else 0
            })
            
        return {
            "data_confidence": data_confidence,
            "total_sessions": sessions,
            "zones": zones
        }
