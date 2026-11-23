import os
import sqlite3
import time
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker, declarative_base

# Buat database di .run folder agar terpisah dari file repo yang ter-commit
DB_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".run"))
os.makedirs(DB_DIR, exist_ok=True)
SQLALCHEMY_DATABASE_URL = f"sqlite:///{os.path.join(DB_DIR, 'ecoaims.db')}"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False, "timeout": 30}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


@event.listens_for(Engine, "connect")
def _sqlite_set_pragmas(dbapi_connection, connection_record) -> None:
    if not isinstance(dbapi_connection, sqlite3.Connection):
        return
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA synchronous=NORMAL;")
    cursor.execute("PRAGMA journal_size_limit=67108864;")
    cursor.execute("PRAGMA cache_size=-20000;")
    cursor.execute("PRAGMA mmap_size=134217728;")
    cursor.execute("PRAGMA temp_store=MEMORY;")
    cursor.execute("PRAGMA busy_timeout=5000;")
    cursor.close()


def sqlite_busy_retry(
    fn,
    *,
    max_attempts: int = 8,
    base_delay_s: float = 0.05,
    max_delay_s: float = 1.0,
):
    last_exc: Exception | None = None
    attempts = max(1, int(max_attempts))
    for attempt in range(attempts):
        try:
            return fn()
        except OperationalError as e:
            msg = str(getattr(e, "orig", e)).lower()
            if "database is locked" not in msg and "database schema is locked" not in msg and "sqlite_busy" not in msg:
                raise
            last_exc = e
        except Exception as e:
            msg = str(e).lower()
            if "database is locked" not in msg and "database schema is locked" not in msg and "sqlite_busy" not in msg:
                raise
            last_exc = e
        delay = min(float(max_delay_s), float(base_delay_s) * (2**attempt))
        delay = delay + (0.001 * (attempt + 1))
        time.sleep(delay)
    if last_exc is not None:
        raise last_exc
    raise RuntimeError("sqlite_busy_retry exceeded attempts")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
