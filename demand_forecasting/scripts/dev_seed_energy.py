import argparse
import os
import json
import random
import datetime as dt
from datetime import timezone


def main(records: int, stream_id: str) -> None:
    os.makedirs("output", exist_ok=True)
    now = dt.datetime.now(timezone.utc).replace(tzinfo=None)
    out = []
    for i in range(records):
        t = now - dt.timedelta(minutes=5 * (records - i))
        h = t.hour
        solar = 40.0 if 6 <= h <= 18 else 0.0
        wind = 20.0 + random.uniform(-5, 5)
        grid = 30.0 + random.uniform(-10, 10)
        bio = 10.0 + random.uniform(-3, 3)
        batt = 5.0 + random.uniform(-2, 2)
        out.append(
            {
                "timestamp": t.isoformat() + "Z",
                "stream_id": stream_id,
                "solar": round(solar, 2),
                "wind": round(wind, 2),
                "grid": round(grid, 2),
                "biofuel": round(bio, 2),
                "battery": round(batt, 2),
                "soc_pct": 60.0,
            }
        )
    payload = {
        "source": "file_seed",
        "timestamp": now.isoformat() + "Z",
        "records": out,
        "solar": out[-1]["solar"],
        "wind": out[-1]["wind"],
        "grid": out[-1]["grid"],
        "biofuel": out[-1]["biofuel"],
        "battery": out[-1]["battery"],
        "soc_pct": out[-1]["soc_pct"],
    }
    with open("output/energy_live.json", "w", encoding="utf-8") as f:
        f.write(json.dumps(payload))
    print(json.dumps({"written": "output/energy_live.json", "records": records, "stream_id": stream_id}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--records", type=int, default=int(os.getenv("RECORDS", "24")))
    parser.add_argument("--stream-id", type=str, default=os.getenv("STREAM_ID", "default"))
    args = parser.parse_args()
    main(records=args.records, stream_id=args.stream_id)
