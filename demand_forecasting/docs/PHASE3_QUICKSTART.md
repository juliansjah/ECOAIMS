# Phase-3 Quick Start Guide

## Overview
Phase-3 implements a dual-write database + cache system with per-zone snapshots, automatic reconciliation, and comprehensive monitoring for the indoor sensor data pipeline.

## Prerequisites

### 1. Redis Installation
```bash
# macOS with Homebrew
brew install redis
brew services start redis

# Linux (Ubuntu/Debian)
sudo apt-get update
sudo apt-get install redis-server
sudo systemctl start redis-server

# Verify Redis is running
redis-cli ping
# Should respond: PONG
```

### 2. Python Dependencies
```bash
# Install from requirements.txt
pip install -r requirements.txt

# Or install Phase-3 specific dependencies
pip install redis fastapi uvicorn httpx
```

## Quick Start

### 1. Start the Cache Worker
```bash
# Make script executable
chmod +x scripts/start_cache_worker.sh

# Start the worker
./scripts/start_cache_worker.sh

# Or run directly
python -m api.cache_worker
```

### 2. Test the API Endpoints

#### Health Check
```bash
curl http://localhost:8000/api/v3/cache/health
```

#### Ingest a Reading (Dual-write)
```bash
curl -X POST http://localhost:8000/api/v3/cache/ingest \
  -H "Content-Type: application/json" \
  -d '{
    "zone_id": "zone_a",
    "timestamp_utc": "2024-01-15T10:30:00Z",
    "zone_temp_c": 22.5,
    "zone_rh_pct": 55.0,
    "co2_ppm": 450.0,
    "source": "sensor_001"
  }'
```

#### Get Zone Snapshot
```bash
curl http://localhost:8000/api/v3/cache/snapshot/zone_a
```

#### Trigger Reconciliation
```bash
curl -X POST http://localhost:8000/api/v3/cache/reconcile/zone_a
```

#### Get Metrics
```bash
curl http://localhost:8000/api/v3/cache/metrics
```

## Configuration

### Environment Variables
Create a `.env` file or set environment variables:

```bash
# Redis Configuration
REDIS_URL=redis://localhost:6379
REDIS_PREFIX=ecoaims:indoor

# Cache Settings (optional)
CACHE_SNAPSHOT_TTL_HOURS=24
CACHE_READING_TTL_HOURS=1
CACHE_RECONCILIATION_INTERVAL_MINUTES=5
```

### Integration with Main Application

Add to your main FastAPI app:

```python
# In your main app.py or similar
from api.routes.cache_api import router as cache_router

app = FastAPI()
app.include_router(cache_router)
```

## Monitoring

### 1. Cache Worker Logs
Logs are written to `.run/logs/cache_worker_*.log`

### 2. Redis Monitoring
```bash
# Monitor Redis operations
redis-cli monitor

# Check Redis memory usage
redis-cli info memory

# Check connected clients
redis-cli info clients
```

### 3. Metrics Endpoint
Access metrics at `GET /api/v3/cache/metrics`

Key metrics include:
- Cache hit/miss ratio
- Dual-write success rates
- Snapshot creation statistics
- Reconciliation activity

## Testing

### Run Unit Tests
```bash
pytest tests/test_cache_service.py -v
```

### Manual Testing Script
```python
import asyncio
from api.cache_service import get_cache_service
from api.database import SessionLocal

async def test_phase3():
    cache = get_cache_service()
    db = SessionLocal()
    
    try:
        # Test dual-write
        reading_data = {
            "zone_id": "test_zone",
            "timestamp_utc": "2024-01-15T10:30:00Z",
            "zone_temp_c": 22.5,
            "zone_rh_pct": 55.0,
            "source": "test"
        }
        
        db_success, cache_success = await cache.dual_write_reading(reading_data, db)
        print(f"Dual-write: DB={db_success}, Cache={cache_success}")
        
        # Test snapshot
        snapshot = await cache.create_zone_snapshot("test_zone", db)
        print(f"Snapshot created: v{snapshot.snapshot_version}")
        
        # Test retrieval
        data = await cache.get_zone_snapshot("test_zone")
        print(f"Snapshot data: {len(data['readings'])} readings")
        
    finally:
        db.close()

# Run test
asyncio.run(test_phase3())
```

## Troubleshooting

### Common Issues

#### 1. Redis Connection Failed
```
Error: Redis connection failed
```
**Solution:**
- Ensure Redis is running: `redis-cli ping`
- Check REDIS_URL environment variable
- Verify network connectivity

#### 2. Database Connection Issues
```
Error: Database is locked
```
**Solution:**
- Check if other processes are using the database
- Ensure proper database permissions
- Use WAL mode for better concurrency

#### 3. Cache Inconsistencies
```
Mismatches found during reconciliation
```
**Solution:**
- Run manual reconciliation: `POST /api/v3/cache/reconcile/all`
- Check cache TTL settings
- Verify dual-write success rates

### Log Analysis

Check logs for:
- `ERROR` level messages
- Redis connection failures
- Database write errors
- Reconciliation mismatches

## Performance Tuning

### 1. Adjust TTL Settings
```bash
# Shorter TTL for faster memory recycling
export CACHE_READING_TTL_HOURS=0.5  # 30 minutes
export CACHE_SNAPSHOT_TTL_HOURS=12  # 12 hours
```

### 2. Adjust Intervals
```python
# In cache_worker.py
self.reconciliation_interval = 600  # 10 minutes
self.snapshot_interval = 7200       # 2 hours
```

### 3. Redis Memory Optimization
```bash
# Set max memory policy
redis-cli config set maxmemory 1gb
redis-cli config set maxmemory-policy allkeys-lru
```

## Production Deployment

### 1. Redis Configuration
```bash
# Enable persistence
redis-cli config set save "900 1 300 10 60 10000"

# Set password
redis-cli config set requirepass "your_strong_password"
```

### 2. Systemd Service (Linux)
Create `/etc/systemd/system/ecoaims-cache.service`:
```ini
[Unit]
Description=ECO-AIMS Cache Worker
After=network.target redis.service

[Service]
Type=simple
User=ecoaims
WorkingDirectory=/opt/ecoaims
Environment=REDIS_URL=redis://localhost:6379
ExecStart=/usr/bin/python3 -m api.cache_worker
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

### 3. Docker Compose
```yaml
version: '3.8'
services:
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
    command: redis-server --appendonly yes
  
  cache-worker:
    build: .
    depends_on:
      - redis
    environment:
      - REDIS_URL=redis://redis:6379
    command: python -m api.cache_worker

volumes:
  redis_data:
```

## Next Steps

### 1. Integration Testing
- Test with real sensor data
- Verify performance under load
- Validate data consistency

### 2. Monitoring Setup
- Configure Grafana dashboards
- Set up alerts for cache issues
- Monitor Redis memory usage

### 3. Scaling Considerations
- Redis cluster for high availability
- Database sharding for large datasets
- Load balancing for API endpoints

## Support

For issues or questions:
1. Check the logs in `.run/logs/`
2. Review the [Phase-3 Implementation Documentation](PHASE3_CACHE_IMPLEMENTATION.md)
3. Run tests to verify functionality
4. Check Redis and database connectivity

## License
Part of the ECO-AIMS project. See main project documentation for licensing information.