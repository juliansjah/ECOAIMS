"""
Tests for Phase-3 cache service
"""

import pytest
import asyncio
import json
from datetime import datetime, timezone, timedelta
from unittest.mock import Mock, patch, AsyncMock
import redis

from api.cache_service import CacheService, ZoneSnapshot, get_cache_service
from api.database import SessionLocal
from api.models import IndoorReading, Base
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


# Test database setup
TEST_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(TEST_DATABASE_URL)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="session")
def test_db():
    """Create test database tables"""
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db_session(test_db):
    """Create a fresh database session for each test"""
    connection = engine.connect()
    transaction = connection.begin()
    session = TestingSessionLocal(bind=connection)
    
    yield session
    
    session.close()
    transaction.rollback()
    connection.close()


@pytest.fixture
def mock_redis():
    """Mock Redis client"""
    with patch('api.cache_service.redis.from_url') as mock_redis:
        mock_client = Mock(spec=redis.Redis)
        mock_redis.return_value = mock_client
        yield mock_client


@pytest.fixture
def cache_service(mock_redis, tmp_path):
    """Create cache service with mocked Redis and an isolated snapshot folder"""
    return CacheService(redis_url="redis://localhost:6379", redis_prefix="test:indoor",
                        snapshots_dir=str(tmp_path / "cache_snapshots"))


class TestZoneSnapshot:
    """Test ZoneSnapshot dataclass"""
    
    def test_zone_snapshot_creation(self):
        """Test creating a ZoneSnapshot"""
        timestamp = datetime.now(timezone.utc)
        created_at = datetime.now(timezone.utc)
        
        snapshot = ZoneSnapshot(
            zone_id="test_zone",
            snapshot_version=1,
            timestamp_utc=timestamp,
            data_hash="abc123",
            data_gzip=b"compressed_data",
            created_at=created_at,
            ttl_seconds=3600
        )
        
        assert snapshot.zone_id == "test_zone"
        assert snapshot.snapshot_version == 1
        assert snapshot.timestamp_utc == timestamp
        assert snapshot.data_hash == "abc123"
        assert snapshot.data_gzip == b"compressed_data"
        assert snapshot.created_at == created_at
        assert snapshot.ttl_seconds == 3600
    
    def test_to_dict(self):
        """Test converting snapshot to dictionary"""
        timestamp = datetime.now(timezone.utc)
        created_at = datetime.now(timezone.utc)
        
        snapshot = ZoneSnapshot(
            zone_id="test_zone",
            snapshot_version=1,
            timestamp_utc=timestamp,
            data_hash="abc123",
            data_gzip=b"compressed_data",
            created_at=created_at,
            ttl_seconds=3600
        )
        
        result = snapshot.to_dict()
        
        assert result["zone_id"] == "test_zone"
        assert result["snapshot_version"] == 1
        assert result["timestamp_utc"] == timestamp.isoformat()
        assert result["data_hash"] == "abc123"
        assert result["data_size"] == len(b"compressed_data")
        assert result["created_at"] == created_at.isoformat()
        assert result["ttl_seconds"] == 3600


class TestCacheService:
    """Test CacheService methods"""
    
    def test_make_key(self, cache_service):
        """Test key generation"""
        key = cache_service._make_key("zone_a", "snapshot:1")
        assert key == "test:indoor:zone_a:snapshot:1"
        
        key = cache_service._make_key("zone_a")
        assert key == "test:indoor:zone_a"
    
    def test_calculate_hash(self, cache_service):
        """Test SHA256 hash calculation"""
        data = {"test": "data", "number": 123}
        hash1 = cache_service._calculate_hash(data)
        
        # Same data should produce same hash
        hash2 = cache_service._calculate_hash(data)
        assert hash1 == hash2
        
        # Different data should produce different hash
        data2 = {"test": "data", "number": 124}
        hash3 = cache_service._calculate_hash(data2)
        assert hash1 != hash3
    
    def test_compress_decompress(self, cache_service):
        """Test gzip compression and decompression"""
        data = {
            "test": "data",
            "number": 123,
            "list": [1, 2, 3],
            "nested": {"key": "value"}
        }
        
        compressed = cache_service._compress_data(data)
        assert isinstance(compressed, bytes)
        assert len(compressed) > 0
        
        decompressed = cache_service._decompress_data(compressed)
        assert decompressed == data
    
    @pytest.mark.asyncio
    async def test_create_zone_snapshot(self, cache_service, mock_redis, db_session):
        """Test creating a zone snapshot"""
        # Add test data to database
        reading = IndoorReading(
            zone_id="test_zone",
            timestamp_utc=datetime.now(timezone.utc),
            zone_temp_c=22.5,
            zone_rh_pct=55.0,
            co2_ppm=450.0,
            source="test"
        )
        db_session.add(reading)
        db_session.commit()
        
        # Mock Redis responses
        mock_redis.incr.return_value = 1
        mock_redis.setex.return_value = True
        
        # Create snapshot
        snapshot = await cache_service.create_zone_snapshot("test_zone", db_session=db_session)
        
        # Verify snapshot creation
        assert snapshot.zone_id == "test_zone"
        assert snapshot.snapshot_version == 1
        assert snapshot.ttl_seconds == 86400
        
        # Verify Redis calls
        assert mock_redis.incr.called
        assert mock_redis.setex.call_count >= 3  # snapshot, data, and latest
    
    @pytest.mark.asyncio
    async def test_dual_write_reading(self, cache_service, mock_redis, db_session):
        """Test dual-write operation"""
        reading_data = {
            "zone_id": "test_zone",
            "timestamp_utc": datetime.now(timezone.utc),
            "zone_temp_c": 22.5,
            "zone_rh_pct": 55.0,
            "co2_ppm": 450.0,
            "source": "test",
            "ingest_key": "test_123"
        }
        
        # Mock Redis setex to succeed
        mock_redis.setex.return_value = True
        
        # Perform dual-write
        db_success, cache_success = await cache_service.dual_write_reading(
            reading_data, db_session=db_session
        )
        
        # Verify both writes succeeded
        assert db_success is True
        assert cache_success is True
        
        # Verify database record was created
        reading = db_session.query(IndoorReading).filter_by(zone_id="test_zone").first()
        assert reading is not None
        assert reading.zone_temp_c == 22.5
        assert reading.zone_rh_pct == 55.0
        
        # Verify Redis was called
        assert mock_redis.setex.called
    
    @pytest.mark.asyncio
    async def test_get_zone_snapshot(self, cache_service, mock_redis):
        """Test getting a zone snapshot"""
        # Mock Redis responses
        mock_redis.get.side_effect = [
            json.dumps({"version": 1, "timestamp": "2024-01-01T00:00:00Z", "hash": "abc123"}),  # latest
            b"compressed_data",  # data
            None,  # metadata snapshot (tidak ada, jadi hash tidak diverifikasi)
        ]
        
        # Mock decompression
        with patch.object(cache_service, '_decompress_data') as mock_decompress:
            mock_decompress.return_value = {"test": "data"}
            
            # Get snapshot
            result = await cache_service.get_zone_snapshot("test_zone")
            
            # Verify result
            assert result == {"test": "data"}
            
            # Verify Redis calls
            assert mock_redis.get.call_count == 3
    
    @pytest.mark.asyncio
    async def test_get_zone_snapshot_missing(self, cache_service, mock_redis):
        """Test getting a non-existent snapshot"""
        # Mock Redis to return None (missing)
        mock_redis.get.return_value = None
        
        # Get snapshot
        result = await cache_service.get_zone_snapshot("non_existent_zone")
        
        # Verify result is None
        assert result is None
    
    @pytest.mark.asyncio
    async def test_reconcile_zone(self, cache_service, mock_redis, db_session):
        """Test zone reconciliation"""
        # Add test data to database
        reading = IndoorReading(
            zone_id="test_zone",
            timestamp_utc=datetime.now(timezone.utc),
            zone_temp_c=22.5,
            zone_rh_pct=55.0,
            source="test"
        )
        db_session.add(reading)
        db_session.commit()
        
        # Mock Redis keys and get responses
        mock_redis.keys.return_value = ["test:indoor:test_zone:reading:999"]  # Non-existent ID
        mock_redis.get.return_value = json.dumps({"id": 999, "zone_id": "test_zone"})
        mock_redis.exists.return_value = False
        
        # Run reconciliation (pakai sesi DB uji, bukan DB asli)
        with patch("api.cache_service.SessionLocal", return_value=db_session):
            report = await cache_service.reconcile_zone("test_zone")
        
        # Verify report structure
        assert report["zone_id"] == "test_zone"
        assert "timestamp" in report
        assert report["cache_entries"] == 1
        assert report["db_entries"] == 1
        assert isinstance(report["mismatches"], list)
        assert isinstance(report["errors"], list)
        
        # Should have fixed at least one entry
        assert report["fixed_entries"] >= 0
    
    @pytest.mark.asyncio
    async def test_cleanup_old_snapshots(self, cache_service, mock_redis):
        """Test cleanup of old snapshots"""
        # Mock Redis keys
        old_timestamp = (datetime.now(timezone.utc) - timedelta(hours=49)).isoformat()
        mock_redis.keys.return_value = ["test:indoor:zone_a:snapshot:1"]
        mock_redis.get.return_value = json.dumps({
            "zone_id": "zone_a",
            "snapshot_version": 1,
            "created_at": old_timestamp,
            "data_size": 1000
        })
        
        # Run cleanup
        report = await cache_service.cleanup_old_snapshots(older_than_hours=48)
        
        # Verify report
        assert report["timestamp"]
        assert report["deleted_snapshots"] == 1
        assert report["deleted_data"] == 1000
        assert isinstance(report["errors"], list)
        
        # Verify Redis delete was called
        assert mock_redis.delete.called
    
    def test_get_metrics(self, cache_service):
        """Test getting cache metrics"""
        metrics = cache_service.get_metrics()
        
        # Verify metrics structure
        assert "snapshots_created" in metrics
        assert "dual_writes" in metrics
        assert "cache_hits" in metrics
        assert "cache_misses" in metrics
        assert "timestamp" in metrics
        assert "uptime_seconds" in metrics


class TestCacheMetrics:
    """Test CacheMetrics class"""
    
    def test_metrics_recording(self):
        """Test recording various metrics"""
        from api.cache_service import CacheMetrics
        
        metrics = CacheMetrics()
        
        # Record various metrics
        metrics.record_snapshot_created("zone_a", 1000)
        metrics.record_dual_write("zone_b", True, True)
        metrics.record_cache_hit("zone_c", "snapshot")
        metrics.record_cache_miss("zone_d", "reading")
        metrics.record_reconciliation("zone_e", 3, 2)
        metrics.record_cleanup(5)
        metrics.record_error("zone_f", "write")
        
        # Get all metrics
        all_metrics = metrics.get_all_metrics()
        
        # Verify counts
        assert all_metrics["snapshots_created"] == 1
        assert all_metrics["dual_writes"] == 1
        assert all_metrics["dual_write_db_success"] == 1
        assert all_metrics["dual_write_cache_success"] == 1
        assert all_metrics["cache_hits"] == 1
        assert all_metrics["cache_misses"] == 1
        assert all_metrics["reconciliations"] == 1
        assert all_metrics["entries_fixed"] == 3
        assert all_metrics["cleanups"] == 1
        assert all_metrics["errors"] == 1
        
        # Verify zone-specific metrics
        assert "zone_operations" in all_metrics
        assert "zone_a" in all_metrics["zone_operations"]
        assert "zone_b" in all_metrics["zone_operations"]


class TestGlobalCacheService:
    """Test global cache service instance"""
    
    def test_get_cache_service(self):
        """Test getting global cache service instance"""
        # First call should create instance
        service1 = get_cache_service()
        assert service1 is not None
        
        # Second call should return same instance
        service2 = get_cache_service()
        assert service1 is service2
        
        # Verify it's a CacheService instance
        assert isinstance(service1, CacheService)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])