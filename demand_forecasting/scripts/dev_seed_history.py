import argparse
import random
import sys
import os
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from api.database import SessionLocal, Base, engine
from api.models import SimulationData

def seed_data(stream_id: str, records: int):
    Base.metadata.create_all(bind=engine)
    print(f"Generating {records} mock records for stream_id: '{stream_id}'...")
    now = datetime.now(timezone.utc)
    
    forecast_data = []
    dispatch_data = []
    
    for i in range(records):
        ts = (now - timedelta(hours=records - i)).isoformat()
        forecast_data.append({
            "timestamp": ts,
            "solar": round(random.uniform(0, 50), 2),
            "wind": round(random.uniform(0, 30), 2),
            "grid": round(random.uniform(10, 100), 2),
            "hvac": round(random.uniform(20, 60), 2),
            "lighting": round(random.uniform(5, 15), 2),
            "equipment": round(random.uniform(10, 40), 2)
        })
        dispatch_data.append({
            "timestamp": ts,
            "solar": forecast_data[-1]["solar"],
            "wind": forecast_data[-1]["wind"],
            "grid": max(0, forecast_data[-1]["grid"] - random.uniform(5, 15)),
            "battery_discharge": round(random.uniform(0, 20), 2),
            "battery_charge": round(random.uniform(0, 10), 2),
            "hvac": max(10, forecast_data[-1]["hvac"] - random.uniform(2, 10)),
            "lighting": forecast_data[-1]["lighting"],
            "equipment": forecast_data[-1]["equipment"],
            "strategy": "milp"
        })

    try:
        with SessionLocal() as db:
            f_key = f"forecast_{stream_id}"
            f_record = db.query(SimulationData).filter(SimulationData.id == f_key).first()
            if f_record:
                f_record.data = forecast_data
            else:
                db.add(SimulationData(id=f_key, data=forecast_data))
                
            d_key = f"dispatch_{stream_id}"
            d_record = db.query(SimulationData).filter(SimulationData.id == d_key).first()
            if d_record:
                d_record.data = dispatch_data
            else:
                db.add(SimulationData(id=d_key, data=dispatch_data))
                
            db.commit()
            print("Successfully seeded data to SQLite database!")
            
    except Exception as e:
        print(f"Error saving to database: {e}")
        sys.exit(1)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed mock historical data")
    parser.add_argument("--records", type=int, default=24)
    parser.add_argument("--stream-id", type=str, default="default")
    args = parser.parse_args()
    seed_data(args.stream_id, args.records)
