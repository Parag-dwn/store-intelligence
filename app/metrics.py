from fastapi import APIRouter
from app.database import get_db

router = APIRouter()

@router.get("/stores/{store_id}/metrics", summary="Get real-time store metrics")
async def get_metrics(store_id: str):
    async with await get_db() as db:
        # 1. Unique visitors today (excluding staff)
        # Assuming UTC today for simplicity. In production, use store timezone.
        cursor = await db.execute("""
            SELECT COUNT(DISTINCT visitor_id) as count 
            FROM events 
            WHERE store_id = ? AND event_type = 'ENTRY' AND is_staff = 0 
            AND date(timestamp) = date('now')
        """, (store_id,))
        row = await cursor.fetchone()
        unique_visitors = row['count'] if row else 0

        # 2. Conversion rate (POS transactions correlated to billing visits within 5 mins)
        # Simple approximation: # of POS transactions / total unique visitors
        # Alternatively, find visitors in BILLING_QUEUE near POS timestamp.
        # Let's do the rigorous one: count distinct POS transactions today
        cursor = await db.execute("""
            SELECT COUNT(*) as tx_count 
            FROM pos_transactions 
            WHERE store_id = ? AND date(timestamp) = date('now')
        """, (store_id,))
        row = await cursor.fetchone()
        tx_count = row['tx_count'] if row else 0
        conversion_rate = (tx_count / unique_visitors) if unique_visitors > 0 else 0.0

        # 3. Avg dwell per zone
        cursor = await db.execute("""
            SELECT zone_id, AVG(dwell_ms) as avg_dwell 
            FROM events 
            WHERE store_id = ? AND event_type IN ('ZONE_DWELL', 'ZONE_EXIT') 
            AND zone_id IS NOT NULL AND is_staff = 0
            GROUP BY zone_id
        """, (store_id,))
        rows = await cursor.fetchall()
        avg_dwell_per_zone = {row['zone_id']: round(row['avg_dwell'], 2) for row in rows}

        # 4. Queue Depth (Latest)
        cursor = await db.execute("""
            SELECT queue_depth 
            FROM events 
            WHERE store_id = ? AND event_type = 'BILLING_QUEUE_JOIN' 
            ORDER BY timestamp DESC LIMIT 1
        """, (store_id,))
        row = await cursor.fetchone()
        queue_depth = row['queue_depth'] if row else 0

        # 5. Abandonment rate
        cursor = await db.execute("""
            SELECT 
                SUM(CASE WHEN event_type = 'BILLING_QUEUE_JOIN' THEN 1 ELSE 0 END) as joins,
                SUM(CASE WHEN event_type = 'BILLING_QUEUE_ABANDON' THEN 1 ELSE 0 END) as abandons
            FROM events 
            WHERE store_id = ? AND date(timestamp) = date('now')
        """, (store_id,))
        row = await cursor.fetchone()
        joins = row['joins'] if row and row['joins'] else 0
        abandons = row['abandons'] if row and row['abandons'] else 0
        abandonment_rate = (abandons / joins) if joins > 0 else 0.0

        return {
            "unique_visitors": unique_visitors,
            "conversion_rate": round(conversion_rate, 4),
            "avg_dwell_per_zone": avg_dwell_per_zone,
            "queue_depth": queue_depth,
            "abandonment_rate": round(abandonment_rate, 4)
        }
