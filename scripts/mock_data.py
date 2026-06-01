import csv
from collections import defaultdict
from datetime import datetime
from pathlib import Path
import asyncio
import sys

# Ensure we can import app modules
sys.path.append(str(Path(__file__).parent.parent))
from app.database import get_db, init_db

async def generate_mock_data():
    await init_db()
    
    # 1. Parse real POS Transactions from evaluation CSV
    csv_input_path = Path("detail/Brigade_Bangalore_10_April_26 (1)bc6219c.csv")
    csv_output_path = Path("data/pos_transactions.csv")
    
    if not csv_input_path.exists():
        print(f"Error: Real POS source file not found at {csv_input_path}")
        return
        
    print(f"Reading real POS data from {csv_input_path}...")
    
    # Group by order_id to aggregate multiple items per order into a single basket value
    unique_orders = defaultdict(float)
    order_times = {}
    store_id = "ST1008" # Evaluation store ID
    
    with open(csv_input_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            o_id = row.get("order_id")
            o_date = row.get("order_date")
            o_time = row.get("order_time")
            total_amt = row.get("total_amount")
            
            if not o_id:
                continue
                
            try:
                amt = float(total_amt) if total_amt else 0.0
            except ValueError:
                amt = 0.0
                
            unique_orders[o_id] += amt
            
            if o_date and o_time:
                try:
                    # Convert DD-MM-YYYY HH:MM:SS to YYYY-MM-DDTHH:MM:SSZ
                    dt = datetime.strptime(f"{o_date} {o_time}", "%d-%m-%Y %H:%M:%S")
                    order_times[o_id] = dt.isoformat() + "Z"
                except Exception:
                    pass

    transactions = []
    for o_id, basket_value in unique_orders.items():
        # Get formatted timestamp
        ts = order_times.get(o_id)
        if not ts:
            # Fallback timestamp if not parsed successfully
            ts = "2026-04-10T12:00:00Z"
            
        transactions.append({
            "store_id": store_id,
            "transaction_id": f"TXN_{o_id}",
            "timestamp": ts,
            "basket_value_inr": round(basket_value, 2)
        })
        
    # Write to data/pos_transactions.csv
    csv_output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["store_id", "transaction_id", "timestamp", "basket_value_inr"])
        writer.writeheader()
        writer.writerows(transactions)
        
    print(f"Saved {len(transactions)} grouped transactions to {csv_output_path}")

    # Seed transactions into SQLite
    async with await get_db() as db:
        # Clear existing mock transactions first to ensure pure data
        await db.execute("DELETE FROM pos_transactions")
        
        for txn in transactions:
            await db.execute(
                "INSERT OR IGNORE INTO pos_transactions (transaction_id, store_id, timestamp, basket_value_inr) VALUES (?, ?, ?, ?)",
                (txn["transaction_id"], txn["store_id"], txn["timestamp"], txn["basket_value_inr"])
            )
        await db.commit()
        
    print(f"Successfully seeded {len(transactions)} real POS transactions into the database.")

if __name__ == "__main__":
    asyncio.run(generate_mock_data())
