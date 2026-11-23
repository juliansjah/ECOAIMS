# ECOAIMS Indoor Phase-1 (DE) - Migrations & Rollback

## Overview

This document describes the database migrations required for ECOAIMS Indoor Phase-1 (DE only) and the rollback procedures.

**Important**: All INDOOR_* feature flags default to `false` in examples and configurations. Zero modifications are made to existing energy-live / energy pipeline code paths.

## Migration Steps

### Prerequisites

- FastAPI application (port 8008)
- Pydantic v2
- SQLAlchemy 2.x
- SQLite backend
- Database directory: `.run/ecoaims.db`

### Auto-Migration on Startup

The application uses SQLAlchemy's declarative base with `create_all()` to automatically manage schema:

```python
# From api/app_factory.py
Base.metadata.create_all(bind=engine)
```

**When the app starts**, the following tables are created if they don't exist:

1. **indoor_readings** - Main sensor readings table
2. **indoor_readings_rejected** - Rejected records (validation failures)
3. **indoor_ingest_idempotency** - Idempotency keys for deduplication

All tables include proper indexes on:
- `(timestamp_utc)`
- `(zone_id, timestamp_utc)`

### Database Configuration

On every new SQLite connection, the following PRAGMA statements are executed (see `api/database.py`):

```sql
PRAGMA journal_mode=WAL;                    -- Write-Ahead Logging
PRAGMA synchronous=NORMAL;                 -- Balance safety & performance
PRAGMA journal_size_limit=67108864;         -- 64MB journal limit
PRAGMA cache_size=-20000;                   -- 20MB cache
PRAGMA mmap_size=134217728;                 -- 128MB memory-mapped I/O
PRAGMA temp_store=MEMORY;                   -- Temporary tables in RAM
PRAGMA busy_timeout=5000;                   -- 5 second lock timeout
```

These ensure:
- **Durability**: WAL mode with fsync on critical operations
- **Performance**: Memory caching and memory-mapped I/O
- **Concurrency**: Reasonable busy timeout for retries

### Table Schemas

#### indoor_readings

```
id (INTEGER PRIMARY KEY AUTOINCREMENT)
zone_id (STRING NOT NULL)
timestamp_utc (DATETIME NOT NULL)
zone_temp_c (FLOAT NOT NULL)
zone_rh_pct (FLOAT NOT NULL)
co2_ppm (FLOAT)
source (STRING NOT NULL DEFAULT='unknown')
ingest_key (STRING) -- Idempotency key
created_at (DATETIME DEFAULT=now)

INDEXES:
  ix_indoor_readings_timestamp_utc
  ix_indoor_readings_zone_id_timestamp_utc
```

#### indoor_readings_rejected

```
id (INTEGER PRIMARY KEY AUTOINCREMENT)
zone_id (STRING)
timestamp_utc (DATETIME)
raw_payload (JSON)
reason (STRING NOT NULL)
source (STRING NOT NULL DEFAULT='unknown')
ingest_key (STRING)
created_at (DATETIME DEFAULT=now)

INDEXES:
  ix_indoor_readings_rejected_timestamp_utc
  ix_indoor_readings_rejected_zone_id_timestamp_utc
```

#### indoor_ingest_idempotency

```
ingest_key (STRING PRIMARY KEY)
source (STRING NOT NULL DEFAULT='unknown')
request_sha256 (STRING NOT NULL)
status (STRING NOT NULL DEFAULT='ok')
response_json (JSON)
created_at (DATETIME DEFAULT=now)
```

## Verification

### Check Migration Status

Use the `/health/debug` endpoint to verify database health:

```bash
curl http://localhost:8008/health/debug
```

Expected response (success):

```json
{
  "ok": true,
  "status": "healthy",
  "database": {
    "connected": true,
    "journal_mode": "WAL",
    "journal_mode_ok": true,
    "synchronous": 1,
    "journal_size_limit": 67108864,
    "cache_size": -20000,
    "mmap_size": 134217728
  },
  "indoor_features": {
    "sensor_enabled": false,
    "csv_enabled": false,
    "precooling_zones": ""
  },
  "ts": 1234567890
}
```

### Check Table Existence

From SQLite CLI:

```sql
sqlite3 .run/ecoaims.db
sqlite> .tables
indoor_readings indoor_readings_rejected indoor_ingest_idempotency
sqlite> .schema indoor_readings
-- Shows table definition
```

## Rollback Procedures

### Full Rollback (Delete All Indoor Tables)

**WARNING**: This will permanently delete all indoor sensor data.

```bash
# Option 1: Using SQLite CLI
sqlite3 .run/ecoaims.db << EOF
DROP TABLE IF EXISTS indoor_ingest_idempotency;
DROP TABLE IF EXISTS indoor_readings_rejected;
DROP TABLE IF EXISTS indoor_readings;
VACUUM;
EOF

# Option 2: Using Python
from api.database import engine
from sqlalchemy import text

with engine.connect() as conn:
    conn.execute(text("DROP TABLE IF EXISTS indoor_ingest_idempotency;"))
    conn.execute(text("DROP TABLE IF EXISTS indoor_readings_rejected;"))
    conn.execute(text("DROP TABLE IF EXISTS indoor_readings;"))
    conn.execute(text("VACUUM;"))
    conn.commit()
```

### Partial Rollback (Clear Data Only)

To keep table structure but remove all data:

```bash
sqlite3 .run/ecoaims.db << EOF
DELETE FROM indoor_ingest_idempotency;
DELETE FROM indoor_readings_rejected;
DELETE FROM indoor_readings;
VACUUM;
EOF
```

### Rollback Idempotency Records

To reset idempotency tracking (allows re-ingesting with same keys):

```bash
sqlite3 .run/ecoaims.db << EOF
DELETE FROM indoor_ingest_idempotency;
VACUUM;
EOF
```

### Rollback Feature Flags

To disable all Indoor Phase-1 features:

```bash
# Unset environment variables
unset INDOOR_SENSOR_ENABLED
unset INDOOR_CSV_ENABLED
unset PRECOOOLING_INDOOR_ACTUATION_ZONES

# Or explicitly set to false/empty
export INDOOR_SENSOR_ENABLED=false
export INDOOR_CSV_ENABLED=false
export PRECOOOLING_INDOOR_ACTUATION_ZONES=""
```

## Disaster Recovery

### Backup Database Before Migration

```bash
# Create backup
cp .run/ecoaims.db .run/ecoaims.db.backup.$(date +%Y%m%d_%H%M%S)

# Verify backup
sqlite3 .run/ecoaims.db.backup.* ".tables"
```

### Restore from Backup

```bash
# If migration failed, restore:
cp .run/ecoaims.db.backup.YYYYMMDD_HHMMSS .run/ecoaims.db

# Restart application
```

## Monitoring

### Database Size

```bash
# Check database file size
ls -lh .run/ecoaims.db
ls -lh .run/ecoaims.db-wal
ls -lh .run/ecoaims.db-shm

# Check row counts
sqlite3 .run/ecoaims.db << EOF
SELECT 'indoor_readings' as table_name, COUNT(*) as row_count FROM indoor_readings
UNION ALL
SELECT 'indoor_readings_rejected', COUNT(*) FROM indoor_readings_rejected
UNION ALL
SELECT 'indoor_ingest_idempotency', COUNT(*) FROM indoor_ingest_idempotency;
EOF
```

### WAL Checkpoint

The WAL (Write-Ahead Log) is automatically managed. Manual checkpoint:

```bash
sqlite3 .run/ecoaims.db "PRAGMA wal_checkpoint(RESTART);"
```

## Feature Flags

All Indoor Phase-1 features are disabled by default. To enable:

```bash
# Enable sensor ingestion
export INDOOR_SENSOR_ENABLED=true

# Enable CSV uploads
export INDOOR_CSV_ENABLED=true

# Specify precooling zones for actuation (comma-separated)
export PRECOOOLING_INDOOR_ACTUATION_ZONES="zone_a,zone_b,zone_c"
```

**Default Configuration** (from examples):

```bash
INDOOR_SENSOR_ENABLED=false
INDOOR_CSV_ENABLED=false
PRECOOOLING_INDOOR_ACTUATION_ZONES=""
```

## Testing Migration

### Pre-Migration Checks

1. Backup current database
2. Verify no active connections to `.run/ecoaims.db`
3. Check available disk space (at least 100MB)

### Post-Migration Checks

1. Verify `/health/debug` returns `"ok": true` and `"journal_mode": "WAL"`
2. Check table existence with `.tables` command
3. Verify row counts are as expected
4. Test feature endpoints with flags enabled:
   - `POST /api/sensors/indoor-live` (requires `INDOOR_SENSOR_ENABLED`)
   - `POST /api/v1/data/indoor/raw` (requires sensor enabled)

## Support & Troubleshooting

### Common Issues

**Issue**: Database locked
- Ensure no other processes access `.run/ecoaims.db`
- Check WAL mode is enabled
- Wait for in-flight transactions to complete

**Issue**: /health/debug shows `"journal_mode": "DELETE"`
- Connection established before PRAGMA settings
- Restart application to reinitialize connections
- Check database.py PRAGMA event listener is registered

**Issue**: Permission denied on .run/ecoaims.db
- Ensure FastAPI process has read/write permissions
- Check file ownership: `ls -l .run/ecoaims.db`
- Fix with: `chmod 664 .run/ecoaims.db`

## References

- [SQLAlchemy Events](https://docs.sqlalchemy.org/en/20/core/events.html)
- [SQLite PRAGMA Statements](https://www.sqlite.org/pragma.html)
- [SQLite WAL Mode](https://www.sqlite.org/wal.html)
- [ECOAIMS Backend Architecture](ARCHITECTURE.md)
