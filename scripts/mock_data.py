import csv
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
import uuid
import asyncio

# Need to import our DB initialization to insert historical mock data
import sys
sys.path.append(str(Path(__file__).parent.parent))
from app.database import get_db, init_db

async def generate_mock_data():
    await init_db()
    
    # 1. Generate POS Transactions (around the time of our events)
    # The video events were generated on May 31, 2026. Let's create transactions around then.
    base_time = datetime(2026, 5, 31, 1, 52, tzinfo=timezone.utc)
    
    csv_path = Path("data/pos_transactions.csv")
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    
    transactions = []
    for i in range(15):
        # random offset from base time, say -5 to +10 mins
        offset = timedelta(seconds=random.randint(-300, 600))
        txn_time = base_time + offset
        
        txn = {
            "store_id": "STORE_BLR_002",
            "transaction_id": f"TXN_{uuid.uuid4().hex[:8]}",
            "timestamp": txn_time.isoformat(),
            "basket_value_inr": round(random.uniform(200.0, 5000.0), 2)
        }
        transactions.append(txn)
        
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["store_id", "transaction_id", "timestamp", "basket_value_inr"])
        writer.writeheader()
        writer.writerows(transactions)
        
    # Also seed them into the database
    async with await get_db() as db:
        for txn in transactions:
            await db.execute(
                "INSERT OR IGNORE INTO pos_transactions (transaction_id, store_id, timestamp, basket_value_inr) VALUES (?, ?, ?, ?)",
                (txn["transaction_id"], txn["store_id"], txn["timestamp"], txn["basket_value_inr"])
            )
        await db.commit()
    print(f"Generated {len(transactions)} mock POS transactions.")

if __name__ == "__main__":
    asyncio.run(generate_mock_data())
