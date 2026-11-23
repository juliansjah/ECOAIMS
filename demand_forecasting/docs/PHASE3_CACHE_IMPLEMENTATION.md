# Phase-3 Implementation: Dual-write DB + Cache

## Overview
Phase-3 implements a sophisticated caching layer with dual-write pattern, per-zone snapshots (filesystem-based), and automatic reconciliation for the indoor sensor data pipeline.

## Architecture Components

### 1. Dual-write Database + Cache
- **Pattern**: Write to both database (SQLite) and cache (Redis) simultaneously
- **Consistency**: Immediate consistency with fallback handling
- **Failure Handling**: Individual write failures don't block the other write
- **Auto-snapshot**: After every successful insert, a snapshot is automatically created

### 2. Per-zone Snapshots (Filesystem-based)
- **Snapshot Versioning**: Each snapshot has incremental version number
- **Atomic Writes**: `latest.json` uses atomic rename (write to temp file, then `os.rename()`)
- **SHA256 Integrity**: Checksum stored in separate `.sha256` file, verified on read
- **Archive**: Old snapshots are gzipped and moved to `archive/{zone_id}/` directory
- **Retention**: Configurable archive retention (default 7 days)

### 3. Snapshot Version Management
- Version tracking in Redis (with filesystem fallback)
- Latest snapshot pointer via `latest.json` (filesystem) + Redis
- Historical snapshot retention via archive directory

### 4. Background Operations
- **Gzip Compression**: Old snapshots gzipped and archived
- **Retention Policies**: Automatic cleanup of old data from archive
- **Reconciler**: Periodic cache-database consistency checks + filesystem SHA256 verification

### 5. Metrics & Monitoring
- **Grafana Metrics**: `cache_hit`, `cache_mismatch_count`, and more in Prometheus format
- **Health Checks**: Redis and database connectivity
- **Performance Metrics**: Operation latencies, data sizes
- **Prometheus Endpoint**: `GET /metrics` and `GET /api/v3/cache/metrics/prometheus`

## Implementation Files

### Core Components
- [`api/cache_service.py`](../api/cache_service.py) - Main cache service implementation
- [`api/cache_worker.py`](../api/cache_worker.py) - Background worker for maintenance tasks
- [`api/routes/cache_api.py`](../api/routes/cache_api.py) - API endpoints for cache operations

### Database Models
- Existing `IndoorReading` model extended with cache integration
- No schema changes required for Phase-3

## Configuration

### Environment Variables
```bash
# Redis Configuration
REDIS_URL=redis://localhost:6379
REDIS_PREFIX=ecoaims:indoor

# Cache Settings
CACHE_SNAPSHOT_TTL_HOURS=24
CACHE_READING_TTL_HOURS=1
CACHE_RECONCILIATION_INTERVAL_MINUTES=5
CACHE_SNAPSHOT_INTERVAL_HOURS=1
CACHE_CLEANUP_INTERVAL_HOURS=24
```

### Default Values
- Snapshot TTL: 24 hours
- Reading cache TTL: 1 hour
- Reconciliation: Every 5 minutes
- Snapshot creation: Every 1 hour
- Cleanup: Every 24 hours

## API Endpoints

### Dual-write Ingestion
```
POST /api/v3/cache/ingest
```
Ingest reading with dual-write to database and cache.

**Request Body:**
```json
{
  "zone_id": "zone_a",
  "timestamp_utc": "2024-01-15T10:30:00Z",
  "zone_temp_c": 22.5,
  "zone_rh_pct": 55.0,
  "co2_ppm": 450.0,
  "source": "sensor_001",
  "ingest_key": "req_123456"
}
```

### Snapshot Management
```
GET /api/v3/cache/snapshot/{zone_id}
```
Get snapshot for a zone (latest or specific version).

```
POST /api/v3/cache/snapshot/create/{zone_id}
```
Manually create snapshot for a zone.

### Reconciliation
```
POST /api/v3/cache/reconcile/{zone_id}
```
Trigger reconciliation for a specific zone.

```
POST /api/v3/cache/reconcile/all
```
Trigger reconciliation for all zones (background task).

### Metrics & Health
```
GET /api/v3/cache/metrics
```
Get cache performance metrics.

```
GET /api/v3/cache/health
```
Health check for cache service.

```
GET /api/v3/cache/zones
```
List all zones with cache status.

### Cleanup
```
POST /api/v3/cache/cleanup
```
Trigger cleanup of old snapshots.

## Data Flow

### 1. Ingestion Flow
```
Sensor Data → API Endpoint → Dual-write Service
                                   ↓
                    [Database] ←→ [Cache]
                                   ↓
                          Background Snapshot Creation
```

### 2. Snapshot Creation Flow
```
Trigger (time-based, manual, or auto after insert) → Query DB for zone data
                                                          ↓
                                                  Calculate SHA256 hash
                                                          ↓
                                                  Archive old snapshot (gzip → archive/{zone_id}/)
                                                          ↓
                                                  Write snapshot_v{N}.json (atomic rename)
                                                          ↓
                                                  Write snapshot_v{N}.sha256 (atomic rename)
                                                          ↓
                                                  Write latest.json (atomic rename via temp file)
                                                          ↓
                                                  Store compressed data in Redis (fast access)
                                                          ↓
                                                  Update latest snapshot pointer in Redis
```

### 3. Reconciliation Flow
```
Periodic Trigger → For each zone:
                    ↓
            Compare cache entries vs DB entries
                    ↓
            Identify mismatches (cache-only or DB-only)
                    ↓
            Fix inconsistencies
                    ↓
            Generate reconciliation report
```

## Metrics for Grafana

### Prometheus Metrics Endpoint
- `GET /metrics` - Global metrics endpoint (Prometheus format)
- `GET /api/v3/cache/metrics/prometheus` - Cache-specific Prometheus metrics
- `GET /api/v3/cache/metrics` - Cache metrics in JSON format

### Key Metrics (Prometheus Format)
1. **Cache Performance**
   - `ecoaims_cache_hit_total` - Total cache hits (counter)
   - `ecoaims_cache_miss_total` - Total cache misses (counter)
   - `ecoaims_cache_mismatch_count` - Total cache mismatches detected (counter)

2. **Write Operations**
   - `ecoaims_cache_dual_writes_total` - Total dual-write operations (counter)
   - `ecoaims_cache_errors_total` - Total cache errors (counter)

3. **Snapshot Operations**
   - `ecoaims_cache_snapshots_created_total` - Total snapshots created (counter)

4. **Reconciliation**
   - `ecoaims_cache_reconciliations_total` - Total reconciliation runs (counter)
   - `ecoaims_cache_entries_fixed_total` - Entries fixed during reconciliation (counter)

### Grafana Dashboard
Create a dashboard with:
- Cache performance panel (hits/misses/mismatches)
- Write success rate panel
- Snapshot statistics panel
- Reconciliation activity panel
- System health status panel

## Error Handling

### Write Failures
- **Database write fails**: Cache write continues, error logged
- **Cache write fails**: Database write continues, error logged
- **Both fail**: Operation fails, retry mechanism available

### Cache Service Failures
- Redis connection loss: Graceful degradation to database-only mode
- Automatic reconnection attempts
- Health endpoint reports connection status

### Data Consistency
- Reconciliation process fixes inconsistencies
- SHA256 hashing ensures data integrity
- Version tracking prevents data corruption

## Deployment

### 1. Prerequisites
- Redis server running (local or remote)
- Python 3.8+ with dependencies installed
- SQLite database with indoor readings table

### 2. Installation
```bash
# Install Redis (if not already installed)
# On macOS:
brew install redis

# Start Redis
redis-server

# Install Python dependencies
pip install redis gzip
```

### 3. Starting the Services
```bash
# Start the cache worker (background)
python -m api.cache_worker &

# Or run as service
./scripts/start_cache_worker.sh
```

### 4. Integration with Main API
Add cache API routes to main FastAPI application:
```python
from api.routes.cache_api import router as cache_router
app.include_router(cache_router)
```

## Testing

### Unit Tests
```bash
# Run cache service tests
pytest tests/test_cache_service.py

# Run API tests
pytest tests/test_cache_api.py
```

### Integration Tests
1. Test dual-write with database and cache
2. Test snapshot creation and retrieval
3. Test reconciliation process
4. Test error scenarios (Redis down, DB errors)

### Performance Tests
1. Load test with concurrent writes
2. Snapshot creation with large datasets
3. Reconciliation with many zones

## Monitoring & Alerting

### Alerts to Configure
1. **Redis Down Alert**: When Redis connection fails for > 5 minutes
2. **High Cache Miss Rate**: When cache miss ratio > 30%
3. **Reconciliation Failures**: When reconciliation errors occur
4. **Snapshot Creation Failures**: When snapshot creation fails repeatedly

### Logging
- All operations logged with structured JSON
- Error details include zone_id and operation type
- Performance metrics logged periodically

## Maintenance

### Regular Tasks
1. Monitor Redis memory usage
2. Review reconciliation reports
3. Adjust TTL settings based on usage patterns
4. Backup Redis data if persistence is required

### Troubleshooting
1. **Cache inconsistencies**: Run manual reconciliation
2. **Redis memory full**: Increase memory or adjust retention
3. **Performance issues**: Adjust snapshot intervals or compression

## Security Considerations

### Redis Security
- Use password authentication for Redis
- Bind Redis to localhost in production
- Use SSL/TLS for remote Redis connections

### API Security
- Rate limiting on ingestion endpoints
- Authentication for administrative endpoints
- Input validation for all API parameters

## Future Enhancements

### Planned Features
1. **Multi-level Caching**: Add in-memory cache layer before Redis
2. **Predictive Preloading**: Pre-load cache based on usage patterns
3. **Cross-zone Analytics**: Cache aggregated metrics across zones
4. **Machine Learning Integration**: Cache ML model predictions

### Scalability Improvements
1. **Redis Cluster**: Support for Redis cluster mode
2. **Database Sharding**: Shard by zone for large deployments
3. **Async Compression**: Use more efficient compression algorithms

## Conclusion
Phase-3 provides a robust caching layer that improves performance while maintaining data consistency. The dual-write pattern ensures reliability, while automatic reconciliation maintains consistency between cache and database.