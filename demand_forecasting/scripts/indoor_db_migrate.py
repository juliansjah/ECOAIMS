from __future__ import annotations

import argparse

from api.database import engine, Base


def _apply() -> int:
    Base.metadata.create_all(bind=engine)
    return 0


def _rollback() -> int:
    drop = [
        "DROP TABLE IF EXISTS indoor_readings;",
        "DROP TABLE IF EXISTS indoor_readings_rejected;",
        "DROP TABLE IF EXISTS indoor_ingest_idempotency;",
    ]
    with engine.begin() as conn:
        for stmt in drop:
            conn.exec_driver_sql(stmt)
    return 0


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("command", choices=["apply", "rollback"])
    args = p.parse_args()
    if args.command == "apply":
        return _apply()
    return _rollback()


if __name__ == "__main__":
    raise SystemExit(main())
