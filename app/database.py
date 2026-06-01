import aiosqlite
from pathlib import Path

DB_PATH = Path("store_intelligence.db")

class ConnectionWrapper:
    def __init__(self, db):
        self.db = db

    async def __aenter__(self):
        # Already connected, return connection directly without re-awaiting
        return self.db

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.db.close()

async def get_db():
    db = await aiosqlite.connect(DB_PATH)
    db.row_factory = aiosqlite.Row
    return ConnectionWrapper(db)


async def init_db():
    async with await get_db() as db:
        # Create Events table
        await db.execute("""
        CREATE TABLE IF NOT EXISTS events (
            event_id TEXT PRIMARY KEY,
            store_id TEXT NOT NULL,
            camera_id TEXT NOT NULL,
            visitor_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            zone_id TEXT,
            dwell_ms INTEGER,
            is_staff BOOLEAN NOT NULL,
            confidence REAL NOT NULL,
            queue_depth INTEGER,
            sku_zone TEXT,
            session_seq INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """)
        
        # Create POS Transactions table
        await db.execute("""
        CREATE TABLE IF NOT EXISTS pos_transactions (
            transaction_id TEXT PRIMARY KEY,
            store_id TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            basket_value_inr REAL NOT NULL
        )
        """)
        
        # Create indexes for fast querying
        await db.execute("CREATE INDEX IF NOT EXISTS idx_events_store_timestamp ON events(store_id, timestamp)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_events_visitor_id ON events(visitor_id)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_pos_store_timestamp ON pos_transactions(store_id, timestamp)")
        
        await db.commit()

async def get_target_date(db, store_id: str, date_param: str = None) -> str:
    """
    Dynamically resolve the date to query metrics for.
    If date_param is provided, it is returned.
    If not, it queries the database for the latest recorded event date.
    If that is empty, it queries the database for the latest POS transaction date.
    If both are empty, it defaults to today's system date (YYYY-MM-DD).
    """
    if date_param:
        return date_param
    
    # Query latest date from events
    cursor = await db.execute("SELECT date(MAX(timestamp)) as max_date FROM events WHERE store_id = ?", (store_id,))
    row = await cursor.fetchone()
    if row and row['max_date']:
        return row['max_date']
        
    # Query latest date from POS transactions
    cursor = await db.execute("SELECT date(MAX(timestamp)) as max_date FROM pos_transactions WHERE store_id = ?", (store_id,))
    row = await cursor.fetchone()
    if row and row['max_date']:
        return row['max_date']
        
    # Default fallback to today's date
    import datetime
    return datetime.date.today().isoformat()

if __name__ == "__main__":
    import asyncio
    asyncio.run(init_db())
    print("Database initialized.")
