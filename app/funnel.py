from fastapi import APIRouter
from app.database import get_db, get_target_date

router = APIRouter()

@router.get("/stores/{store_id}/funnel", summary="Get conversion funnel metrics")
async def get_funnel(store_id: str, date: str = None):
    async with await get_db() as db:
        # Resolve dynamic target date
        target_date = await get_target_date(db, store_id, date)

        # 1. Entry: Unique sessions (visitors) on target date
        cursor = await db.execute("""
            SELECT COUNT(DISTINCT visitor_id) as count 
            FROM events 
            WHERE store_id = ? AND event_type = 'ENTRY' AND is_staff = 0
            AND date(timestamp) = ?
        """, (store_id, target_date))
        row = await cursor.fetchone()
        entries = row['count'] if row else 0

        # 2. Zone Visit: Visitors who had at least one ZONE_ENTER or ZONE_DWELL on target date
        cursor = await db.execute("""
            SELECT COUNT(DISTINCT visitor_id) as count 
            FROM events 
            WHERE store_id = ? AND event_type IN ('ZONE_ENTER', 'ZONE_DWELL') 
            AND is_staff = 0 AND date(timestamp) = ?
        """, (store_id, target_date))
        row = await cursor.fetchone()
        zone_visits = row['count'] if row else 0

        # 3. Billing Queue: Visitors who generated BILLING_QUEUE_JOIN on target date
        cursor = await db.execute("""
            SELECT COUNT(DISTINCT visitor_id) as count 
            FROM events 
            WHERE store_id = ? AND event_type = 'BILLING_QUEUE_JOIN' 
            AND is_staff = 0 AND date(timestamp) = ?
        """, (store_id, target_date))
        row = await cursor.fetchone()
        billing_queues = row['count'] if row else 0

        # 4. Purchases: Count of pos_transactions on target date
        cursor = await db.execute("""
            SELECT COUNT(*) as tx_count 
            FROM pos_transactions 
            WHERE store_id = ? AND date(timestamp) = ?
        """, (store_id, target_date))
        row = await cursor.fetchone()
        purchases = row['tx_count'] if row else 0

        # Compute drop-offs
        def safe_pct(num, den):
            if den == 0: return 0.0
            return round((num / den) * 100, 2)

        return {
            "funnel": [
                {"stage": "Entry", "count": entries, "drop_off_pct": 0.0},
                {"stage": "Zone Visit", "count": zone_visits, "drop_off_pct": safe_pct(entries - zone_visits, entries)},
                {"stage": "Billing Queue", "count": billing_queues, "drop_off_pct": safe_pct(zone_visits - billing_queues, zone_visits)},
                {"stage": "Purchase", "count": purchases, "drop_off_pct": safe_pct(billing_queues - purchases, billing_queues)}
            ]
        }
