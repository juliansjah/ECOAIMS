"""
Cache Service for Phase-3: Dual-write DB + Cache implementation
Features:
- Dual-write to database and Redis cache
- Per-zone snapshots with versioning (filesystem-based)
- SHA256 integrity checks stored and verified
- Atomic rename for latest.json
- Background gzip compression + archive of old snapshots
- Retention policies
- Reconciler for cache-database consistency
- Metrics for Grafana monitoring (cache_hit, cache_mismatch_count)
"""

import hashlib
import json
import gzip
import asyncio
import time
import os
import shutil
import tempfile
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Tuple, Any
import redis
from sqlalchemy.orm import Session
import logging
from dataclasses import dataclass, asdict
from enum import Enum

from .database import SessionLocal
from .models import IndoorReading

logger = logging.getLogger(__name__)


class CacheStatus(Enum):
    """Status of cache operations"""
    HIT = "hit"
    MISS = "miss"
    STALE = "stale"
    ERROR = "error"


@dataclass
class ZoneSnapshot:
    """Snapshot data for a specific zone"""
    zone_id: str
    snapshot_version: int
    timestamp_utc: datetime
    data_hash: str  # SHA256 of uncompressed JSON data
    data_gzip: bytes  # Gzipped JSON data
    created_at: datetime
    ttl_seconds: int = 3600  # Default 1 hour TTL

    def to_dict(self) -> Dict[str, Any]:
        return {
            "zone_id": self.zone_id,
            "snapshot_version": self.snapshot_version,
            "timestamp_utc": self.timestamp_utc.isoformat(),
            "data_hash": self.data_hash,
            "data_size": len(self.data_gzip),
            "created_at": self.created_at.isoformat(),
            "ttl_seconds": self.ttl_seconds
        }


class CacheService:
    """Main cache service implementing dual-write pattern with filesystem snapshots"""

    def __init__(
        self,
        redis_url: str = "redis://localhost:6379",
        redis_prefix: str = "ecoaims:indoor",
        snapshots_dir: Optional[str] = None
    ):
        self.redis_prefix = redis_prefix
        self.redis_client = redis.from_url(redis_url, decode_responses=False)
        self.metrics = CacheMetrics()

        # Determine snapshots directory
        if snapshots_dir is None:
            base_dir = os.environ.get("CACHE_SNAPSHOTS_DIR", os.path.join(os.getcwd(), "cache_snapshots"))
        else:
            base_dir = snapshots_dir
        self.snapshots_dir = base_dir
        self.archive_dir = os.path.join(base_dir, "archive")

        # Ensure directories exist
        os.makedirs(self.snapshots_dir, exist_ok=True)
        os.makedirs(self.archive_dir, exist_ok=True)

        logger.info(f"CacheService initialized: snapshots_dir={self.snapshots_dir}, archive_dir={self.archive_dir}")

    def _make_key(self, zone_id: str, suffix: str = "") -> str:
        """Create Redis key with prefix"""
        key = f"{self.redis_prefix}:{zone_id}"
        if suffix:
            key = f"{key}:{suffix}"
        return key

    def _compress_data(self, data: Dict[str, Any]) -> bytes:
        """Compress data using gzip"""
        json_str = json.dumps(data, default=str)
        return gzip.compress(json_str.encode('utf-8'))

    def _decompress_data(self, compressed_data: bytes) -> Dict[str, Any]:
        """Decompress gzipped data"""
        json_str = gzip.decompress(compressed_data).decode('utf-8')
        return json.loads(json_str)

    def _calculate_hash(self, data: Dict[str, Any]) -> str:
        """Calculate SHA256 hash of data"""
        json_str = json.dumps(data, sort_keys=True, default=str)
        return hashlib.sha256(json_str.encode('utf-8')).hexdigest()

    def _verify_hash(self, data: Dict[str, Any], expected_hash: str) -> bool:
        """Verify SHA256 hash of data matches expected hash"""
        actual_hash = self._calculate_hash(data)
        return actual_hash == expected_hash

    def _get_zone_dir(self, zone_id: str) -> str:
        """Get the snapshots directory for a specific zone"""
        zone_dir = os.path.join(self.snapshots_dir, zone_id)
        os.makedirs(zone_dir, exist_ok=True)
        return zone_dir

    def _get_zone_archive_dir(self, zone_id: str) -> str:
        """Get the archive directory for a specific zone"""
        archive_zone_dir = os.path.join(self.archive_dir, zone_id)
        os.makedirs(archive_zone_dir, exist_ok=True)
        return archive_zone_dir

    def _get_latest_json_path(self, zone_id: str) -> str:
        """Get path to latest.json for a zone"""
        zone_dir = self._get_zone_dir(zone_id)
        return os.path.join(zone_dir, "latest.json")

    def _get_snapshot_json_path(self, zone_id: str, version: int) -> str:
        """Get path to a specific snapshot JSON file"""
        zone_dir = self._get_zone_dir(zone_id)
        return os.path.join(zone_dir, f"snapshot_v{version}.json")

    def _get_sha256_path(self, zone_id: str, version: int) -> str:
        """Get path to SHA256 checksum file for a snapshot"""
        zone_dir = self._get_zone_dir(zone_id)
        return os.path.join(zone_dir, f"snapshot_v{version}.sha256")

    def _get_archive_snapshot_path(self, zone_id: str, version: int) -> str:
        """Get path for an archived (gzipped) snapshot"""
        archive_zone_dir = self._get_zone_archive_dir(zone_id)
        return os.path.join(archive_zone_dir, f"snapshot_v{version}.json.gz")

    def _write_snapshot_files_atomic(
        self,
        zone_id: str,
        version: int,
        snapshot_data: Dict[str, Any],
        data_hash: str
    ) -> None:
        """
        Write snapshot files using atomic rename pattern.
        Writes to temp file first, then renames to final path.
        This ensures latest.json is never in a partially-written state.
        """
        zone_dir = self._get_zone_dir(zone_id)

        # 1. Write snapshot JSON to temp file, then rename
        snapshot_json = json.dumps(snapshot_data, default=str, indent=2)
        snapshot_path = self._get_snapshot_json_path(zone_id, version)

        fd, tmp_snapshot = tempfile.mkstemp(dir=zone_dir, suffix=".tmp")
        try:
            with os.fdopen(fd, 'w') as f:
                f.write(snapshot_json)
            os.replace(tmp_snapshot, snapshot_path)
        except Exception:
            if os.path.exists(tmp_snapshot):
                os.unlink(tmp_snapshot)
            raise

        # 2. Write SHA256 checksum to temp file, then rename
        sha256_path = self._get_sha256_path(zone_id, version)
        fd, tmp_sha256 = tempfile.mkstemp(dir=zone_dir, suffix=".tmp")
        try:
            with os.fdopen(fd, 'w') as f:
                f.write(f"{data_hash}\n")
            os.replace(tmp_sha256, sha256_path)
        except Exception:
            if os.path.exists(tmp_sha256):
                os.unlink(tmp_sha256)
            raise

        # 3. Write latest.json to temp file, then rename (atomic update)
        latest_path = self._get_latest_json_path(zone_id)
        latest_data = {
            "version": version,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "hash": data_hash,
            "snapshot_file": f"snapshot_v{version}.json",
            "sha256_file": f"snapshot_v{version}.sha256"
        }
        fd, tmp_latest = tempfile.mkstemp(dir=zone_dir, suffix=".tmp")
        try:
            with os.fdopen(fd, 'w') as f:
                json.dump(latest_data, f, indent=2)
            os.replace(tmp_latest, latest_path)
        except Exception:
            if os.path.exists(tmp_latest):
                os.unlink(tmp_latest)
            raise

        logger.debug(f"Atomically wrote snapshot v{version} files for zone {zone_id}")

    def _archive_old_snapshot(self, zone_id: str, old_version: int) -> None:
        """
        Gzip an old snapshot JSON and move it to the archive directory.
        Also moves the SHA256 file to archive.
        """
        snapshot_path = self._get_snapshot_json_path(zone_id, old_version)
        sha256_path = self._get_sha256_path(zone_id, old_version)
        archive_path = self._get_archive_snapshot_path(zone_id, old_version)
        archive_sha256_path = os.path.join(
            self._get_zone_archive_dir(zone_id),
            f"snapshot_v{old_version}.sha256"
        )

        # Gzip the snapshot JSON and write to archive
        if os.path.exists(snapshot_path):
            try:
                with open(snapshot_path, 'rb') as f_in:
                    with gzip.open(archive_path, 'wb') as f_out:
                        shutil.copyfileobj(f_in, f_out)

                # Also move SHA256 file to archive
                if os.path.exists(sha256_path):
                    shutil.move(sha256_path, archive_sha256_path)

                # Remove the original (non-gzipped) snapshot file
                os.unlink(snapshot_path)

                logger.debug(f"Archived old snapshot v{old_version} for zone {zone_id} -> {archive_path}")
            except Exception as e:
                logger.warning(f"Failed to archive old snapshot v{old_version} for zone {zone_id}: {e}")

    def _get_current_version(self, zone_id: str) -> int:
        """Get the current snapshot version for a zone from Redis"""
        version_key = self._make_key(zone_id, "snapshot_version")
        try:
            version = self.redis_client.incr(version_key)
            return version
        except Exception as e:
            logger.error(f"Error getting version for zone {zone_id}: {e}")
            # Fallback: use filesystem to determine version
            zone_dir = self._get_zone_dir(zone_id)
            max_version = 0
            for fname in os.listdir(zone_dir):
                if fname.startswith("snapshot_v") and fname.endswith(".json"):
                    try:
                        v = int(fname.replace("snapshot_v", "").replace(".json", ""))
                        max_version = max(max_version, v)
                    except ValueError:
                        pass
            new_version = max_version + 1
            # Store in Redis for future use
            self.redis_client.set(version_key, new_version)
            return new_version

    async def create_zone_snapshot(
        self,
        zone_id: str,
        db_session: Optional[Session] = None,
        archive_old: bool = True
    ) -> ZoneSnapshot:
        """
        Create a snapshot of all readings for a specific zone.
        Writes to filesystem with atomic rename, SHA256 checksum, and archives old snapshots.
        """
        try:
            # Get data from database
            if db_session is None:
                db = SessionLocal()
                should_close = True
            else:
                db = db_session
                should_close = False

            try:
                # Query latest readings for the zone (last 24 hours by default)
                cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
                readings = db.query(IndoorReading).filter(
                    IndoorReading.zone_id == zone_id,
                    IndoorReading.timestamp_utc >= cutoff
                ).order_by(IndoorReading.timestamp_utc.desc()).limit(1000).all()

                # Prepare data for snapshot
                snapshot_data = {
                    "zone_id": zone_id,
                    "readings": [
                        {
                            "id": r.id,
                            "timestamp_utc": r.timestamp_utc.isoformat(),
                            "zone_temp_c": r.zone_temp_c,
                            "zone_rh_pct": r.zone_rh_pct,
                            "co2_ppm": r.co2_ppm,
                            "source": r.source
                        }
                        for r in readings
                    ],
                    "metadata": {
                        "reading_count": len(readings),
                        "time_range_start": cutoff.isoformat(),
                        "time_range_end": datetime.now(timezone.utc).isoformat()
                    }
                }

                # Calculate SHA256 hash of the uncompressed data
                data_hash = self._calculate_hash(snapshot_data)

                # Get current snapshot version (increment)
                current_version = self._get_current_version(zone_id)

                # Archive old snapshot if it exists and archive_old is True
                if archive_old and current_version > 1:
                    old_version = current_version - 1
                    self._archive_old_snapshot(zone_id, old_version)

                # Compress data for in-memory storage
                compressed_data = self._compress_data(snapshot_data)

                # Create snapshot object
                snapshot = ZoneSnapshot(
                    zone_id=zone_id,
                    snapshot_version=current_version,
                    timestamp_utc=datetime.now(timezone.utc),
                    data_hash=data_hash,
                    data_gzip=compressed_data,
                    created_at=datetime.now(timezone.utc),
                    ttl_seconds=86400  # 24 hours TTL
                )

                # Write snapshot files atomically (JSON + SHA256 + latest.json)
                self._write_snapshot_files_atomic(
                    zone_id=zone_id,
                    version=current_version,
                    snapshot_data=snapshot_data,
                    data_hash=data_hash
                )

                # Also store in Redis for fast access (with TTL)
                snapshot_key = self._make_key(zone_id, f"snapshot:{current_version}")
                self.redis_client.setex(
                    snapshot_key,
                    snapshot.ttl_seconds,
                    json.dumps(snapshot.to_dict(), default=str)
                )

                # Store compressed data separately in Redis
                data_key = self._make_key(zone_id, f"data:{current_version}")
                self.redis_client.setex(data_key, snapshot.ttl_seconds, compressed_data)

                # Update latest snapshot pointer in Redis
                latest_key = self._make_key(zone_id, "latest")
                self.redis_client.setex(
                    latest_key,
                    snapshot.ttl_seconds,
                    json.dumps({
                        "version": current_version,
                        "timestamp": snapshot.timestamp_utc.isoformat(),
                        "hash": data_hash
                    })
                )

                # Update metrics
                self.metrics.record_snapshot_created(zone_id, len(compressed_data))

                logger.info(
                    f"Created snapshot v{current_version} for zone {zone_id} "
                    f"with {len(readings)} readings (SHA256: {data_hash[:16]}...)"
                )
                return snapshot

            finally:
                if should_close and db_session is None:
                    db.close()

        except Exception as e:
            logger.error(f"Error creating snapshot for zone {zone_id}: {e}")
            self.metrics.record_error(zone_id, "snapshot_creation")
            raise

    async def dual_write_reading(
        self,
        reading_data: Dict[str, Any],
        db_session: Optional[Session] = None,
        auto_snapshot: bool = True
    ) -> Tuple[bool, bool]:
        """
        Dual-write: Write to database and cache simultaneously.
        After successful write, automatically creates a snapshot (checklist item #1).

        Args:
            reading_data: The reading data to write
            db_session: Optional database session
            auto_snapshot: If True, automatically create snapshot after insert (default: True)

        Returns: (db_success, cache_success)
        """
        db_success = False
        cache_success = False

        try:
            # 1. Write to database
            if db_session is None:
                db = SessionLocal()
                should_close = True
            else:
                db = db_session
                should_close = False

            try:
                # Create database record
                reading = IndoorReading(
                    zone_id=reading_data["zone_id"],
                    timestamp_utc=reading_data["timestamp_utc"],
                    zone_temp_c=reading_data["zone_temp_c"],
                    zone_rh_pct=reading_data["zone_rh_pct"],
                    co2_ppm=reading_data.get("co2_ppm"),
                    source=reading_data.get("source", "unknown"),
                    ingest_key=reading_data.get("ingest_key")
                )
                db.add(reading)
                db.commit()
                db.refresh(reading)
                db_success = True

                # 2. Write to cache (Redis)
                cache_key = self._make_key(reading_data["zone_id"], f"reading:{reading.id}")
                cache_data = {
                    "id": reading.id,
                    "zone_id": reading.zone_id,
                    "timestamp_utc": reading.timestamp_utc.isoformat(),
                    "zone_temp_c": reading.zone_temp_c,
                    "zone_rh_pct": reading.zone_rh_pct,
                    "co2_ppm": reading.co2_ppm,
                    "source": reading.source,
                    "created_at": reading.created_at.isoformat() if reading.created_at else None
                }

                # Store with 1-hour TTL
                self.redis_client.setex(
                    cache_key,
                    3600,
                    json.dumps(cache_data, default=str)
                )
                cache_success = True

                # 3. Update zone's latest reading cache
                latest_reading_key = self._make_key(reading_data["zone_id"], "latest_reading")
                self.redis_client.setex(
                    latest_reading_key,
                    300,  # 5 minutes TTL for latest reading
                    json.dumps(cache_data, default=str)
                )

                # 4. AUTO-SNAPSHOT: Create snapshot after every insert (checklist item #1)
                if auto_snapshot and db_success:
                    try:
                        # Fire-and-forget snapshot creation (non-blocking)
                        asyncio.ensure_future(
                            self.create_zone_snapshot(
                                reading_data["zone_id"],
                                db_session=db,
                                archive_old=True
                            )
                        )
                    except Exception as snap_err:
                        logger.warning(f"Auto-snapshot after insert failed (non-critical): {snap_err}")

                # Update metrics
                self.metrics.record_dual_write(reading_data["zone_id"], db_success, cache_success)

                logger.debug(f"Dual-write successful for reading {reading.id} in zone {reading_data['zone_id']}")

            finally:
                if should_close:
                    db.close()

        except Exception as e:
            logger.error(f"Error in dual-write: {e}")
            self.metrics.record_error(reading_data.get("zone_id", "unknown"), "dual_write")

        return db_success, cache_success

    async def get_zone_snapshot(
        self,
        zone_id: str,
        version: Optional[int] = None,
        verify_hash: bool = True
    ) -> Optional[Dict[str, Any]]:
        """
        Get snapshot for a zone, optionally by version.
        Verifies SHA256 checksum if verify_hash is True (checklist item #3).

        Args:
            zone_id: Zone identifier
            version: Snapshot version (None = latest)
            verify_hash: If True, verify SHA256 checksum (default: True)

        Returns: Snapshot data dict, or None if not found
        """
        try:
            # Determine which version to fetch
            if version is None:
                # Read latest.json from filesystem (atomic read)
                latest_path = self._get_latest_json_path(zone_id)
                if not os.path.exists(latest_path):
                    # Fallback to Redis
                    latest_key = self._make_key(zone_id, "latest")
                    latest_data = self.redis_client.get(latest_key)
                    if not latest_data:
                        self.metrics.record_cache_miss(zone_id, "snapshot")
                        return None
                    latest_info = json.loads(latest_data)
                    version = latest_info["version"]
                else:
                    try:
                        with open(latest_path, 'r') as f:
                            latest_info = json.load(f)
                        version = latest_info["version"]
                    except (json.JSONDecodeError, KeyError) as e:
                        logger.error(f"Error reading latest.json for zone {zone_id}: {e}")
                        self.metrics.record_cache_miss(zone_id, "snapshot")
                        return None

            # Try to get from filesystem first
            snapshot_path = self._get_snapshot_json_path(zone_id, version)
            sha256_path = self._get_sha256_path(zone_id, version)

            if os.path.exists(snapshot_path) and os.path.exists(sha256_path):
                try:
                    # Read snapshot data
                    with open(snapshot_path, 'r') as f:
                        snapshot_data = json.load(f)

                    # Read expected SHA256 hash
                    with open(sha256_path, 'r') as f:
                        expected_hash = f.read().strip()

                    # Verify SHA256 checksum (checklist item #3)
                    if verify_hash:
                        if not self._verify_hash(snapshot_data, expected_hash):
                            logger.error(
                                f"SHA256 mismatch for zone {zone_id} v{version}: "
                                f"expected {expected_hash}, got {self._calculate_hash(snapshot_data)}"
                            )
                            self.metrics.record_cache_mismatch(zone_id, "sha256_mismatch")
                            # Still return data but with warning flag
                            snapshot_data["_sha256_verified"] = False
                            snapshot_data["_sha256_expected"] = expected_hash
                        else:
                            snapshot_data["_sha256_verified"] = True

                    self.metrics.record_cache_hit(zone_id, "snapshot")
                    return snapshot_data

                except (json.JSONDecodeError, IOError) as e:
                    logger.warning(f"Error reading filesystem snapshot for zone {zone_id}: {e}, falling back to Redis")

            # Fallback to Redis
            data_key = self._make_key(zone_id, f"data:{version}")
            compressed_data = self.redis_client.get(data_key)

            if not compressed_data:
                self.metrics.record_cache_miss(zone_id, "snapshot_data")
                return None

            # Decompress and return
            snapshot_data = self._decompress_data(compressed_data)

            # Verify hash if we have it from Redis
            if verify_hash:
                snapshot_key = self._make_key(zone_id, f"snapshot:{version}")
                snapshot_meta = self.redis_client.get(snapshot_key)
                if snapshot_meta:
                    meta = json.loads(snapshot_meta)
                    expected_hash = meta.get("data_hash")
                    if expected_hash and not self._verify_hash(snapshot_data, expected_hash):
                        logger.error(f"SHA256 mismatch for zone {zone_id} v{version} (Redis)")
                        self.metrics.record_cache_mismatch(zone_id, "sha256_mismatch")
                        snapshot_data["_sha256_verified"] = False
                        snapshot_data["_sha256_expected"] = expected_hash
                    else:
                        snapshot_data["_sha256_verified"] = True

            self.metrics.record_cache_hit(zone_id, "snapshot")
            return snapshot_data

        except Exception as e:
            logger.error(f"Error getting snapshot for zone {zone_id}: {e}")
            self.metrics.record_error(zone_id, "snapshot_retrieval")
            return None

    async def reconcile_zone(self, zone_id: str) -> Dict[str, Any]:
        """
        Reconcile cache and database for a zone.
        Compares filesystem snapshots with database, returns mismatched cache entries.

        Returns reconciliation report with mismatched cache entries.
        """
        report = {
            "zone_id": zone_id,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "cache_entries": 0,
            "db_entries": 0,
            "mismatches": [],
            "fixed_entries": 0,
            "errors": []
        }

        try:
            # Get all cache keys for this zone
            pattern = self._make_key(zone_id, "reading:*")
            cache_keys = self.redis_client.keys(pattern)
            report["cache_entries"] = len(cache_keys)

            # Get database session
            db = SessionLocal()
            try:
                # Get database readings from last 24 hours
                cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
                db_readings = db.query(IndoorReading).filter(
                    IndoorReading.zone_id == zone_id,
                    IndoorReading.timestamp_utc >= cutoff
                ).all()
                report["db_entries"] = len(db_readings)

                # Create lookup of database readings by ID
                db_lookup = {r.id: r for r in db_readings}

                # Check each cache entry
                for cache_key in cache_keys:
                    try:
                        cache_data = self.redis_client.get(cache_key)
                        if not cache_data:
                            continue

                        reading_data = json.loads(cache_data)
                        reading_id = reading_data["id"]

                        if reading_id not in db_lookup:
                            # Reading exists in cache but not in DB - fix by removing from cache
                            self.redis_client.delete(cache_key)
                            report["mismatches"].append({
                                "type": "cache_only",
                                "reading_id": reading_id,
                                "action": "removed_from_cache"
                            })
                            report["fixed_entries"] += 1

                    except Exception as e:
                        report["errors"].append(f"Error processing cache key {cache_key}: {str(e)}")

                # Check for DB entries missing from cache
                for reading_id, reading in db_lookup.items():
                    cache_key = self._make_key(zone_id, f"reading:{reading_id}")
                    if not self.redis_client.exists(cache_key):
                        # DB entry missing from cache - add to cache
                        cache_data = {
                            "id": reading.id,
                            "zone_id": reading.zone_id,
                            "timestamp_utc": reading.timestamp_utc.isoformat(),
                            "zone_temp_c": reading.zone_temp_c,
                            "zone_rh_pct": reading.zone_rh_pct,
                            "co2_ppm": reading.co2_ppm,
                            "source": reading.source,
                            "created_at": reading.created_at.isoformat() if reading.created_at else None
                        }
                        self.redis_client.setex(cache_key, 3600, json.dumps(cache_data, default=str))
                        report["mismatches"].append({
                            "type": "db_only",
                            "reading_id": reading_id,
                            "action": "added_to_cache"
                        })
                        report["fixed_entries"] += 1

                # --- Filesystem snapshot reconciliation ---
                # Check if filesystem snapshots match database state
                zone_dir = self._get_zone_dir(zone_id)
                if os.path.exists(zone_dir):
                    for fname in os.listdir(zone_dir):
                        if fname.startswith("snapshot_v") and fname.endswith(".json"):
                            try:
                                version = int(fname.replace("snapshot_v", "").replace(".json", ""))
                                snapshot_path = os.path.join(zone_dir, fname)
                                sha256_path = os.path.join(zone_dir, f"snapshot_v{version}.sha256")

                                if os.path.exists(snapshot_path) and os.path.exists(sha256_path):
                                    with open(snapshot_path, 'r') as f:
                                        fs_snapshot = json.load(f)

                                    with open(sha256_path, 'r') as f:
                                        stored_hash = f.read().strip()

                                    # Verify SHA256 integrity
                                    actual_hash = self._calculate_hash(fs_snapshot)
                                    if actual_hash != stored_hash:
                                        report["mismatches"].append({
                                            "type": "filesystem_hash_mismatch",
                                            "version": version,
                                            "snapshot_file": fname,
                                            "expected_hash": stored_hash,
                                            "actual_hash": actual_hash,
                                            "action": "hash_mismatch_detected"
                                        })
                                        logger.warning(
                                            f"Filesystem snapshot v{version} for zone {zone_id} "
                                            f"has SHA256 mismatch!"
                                        )

                                    # Verify snapshot reading count matches DB
                                    fs_count = len(fs_snapshot.get("readings", []))
                                    db_count = len(db_readings)
                                    if abs(fs_count - db_count) > 10:  # Allow small tolerance
                                        report["mismatches"].append({
                                            "type": "filesystem_db_count_mismatch",
                                            "version": version,
                                            "snapshot_file": fname,
                                            "fs_reading_count": fs_count,
                                            "db_reading_count": db_count,
                                            "action": "count_mismatch_detected"
                                        })

                            except (ValueError, json.JSONDecodeError, IOError) as e:
                                report["errors"].append(f"Error processing filesystem snapshot {fname}: {str(e)}")

            finally:
                db.close()

            # Update metrics
            self.metrics.record_reconciliation(zone_id, report["fixed_entries"], len(report["mismatches"]))

            logger.info(
                f"Reconciliation for zone {zone_id}: "
                f"{report['fixed_entries']} fixed, "
                f"{len(report['mismatches'])} mismatches detected"
            )

        except Exception as e:
            logger.error(f"Error reconciling zone {zone_id}: {e}")
            report["errors"].append(str(e))

        return report

    async def cleanup_old_snapshots(self, older_than_hours: int = 24) -> Dict[str, Any]:
        """
        Clean up old snapshots based on retention policy.
        Old snapshots in archive/ are deleted; filesystem snapshots are gzipped and archived.
        """
        report = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "deleted_snapshots": 0,
            "archived_snapshots": 0,
            "deleted_data": 0,
            "errors": []
        }

        try:
            cutoff_time = datetime.now(timezone.utc) - timedelta(hours=older_than_hours)

            # Clean up old filesystem snapshots (archive them)
            if os.path.exists(self.snapshots_dir):
                for zone_id in os.listdir(self.snapshots_dir):
                    zone_dir = os.path.join(self.snapshots_dir, zone_id)
                    if not os.path.isdir(zone_dir):
                        continue

                    for fname in os.listdir(zone_dir):
                        if fname.startswith("snapshot_v") and fname.endswith(".json"):
                            fpath = os.path.join(zone_dir, fname)
                            try:
                                mtime = datetime.fromtimestamp(os.path.getmtime(fpath), tz=timezone.utc)
                                if mtime < cutoff_time:
                                    # Extract version
                                    version_str = fname.replace("snapshot_v", "").replace(".json", "")
                                    version = int(version_str)

                                    # Gzip and move to archive
                                    self._archive_old_snapshot(zone_id, version)
                                    report["archived_snapshots"] += 1

                                    # Also clean up SHA256 file if still present
                                    sha256_path = os.path.join(zone_dir, f"snapshot_v{version}.sha256")
                                    if os.path.exists(sha256_path):
                                        os.unlink(sha256_path)

                                    report["deleted_snapshots"] += 1

                            except (ValueError, OSError) as e:
                                report["errors"].append(f"Error archiving {fpath}: {str(e)}")

            # Clean up old archive entries (delete archived snapshots older than retention)
            if os.path.exists(self.archive_dir):
                for zone_id in os.listdir(self.archive_dir):
                    archive_zone_dir = os.path.join(self.archive_dir, zone_id)
                    if not os.path.isdir(archive_zone_dir):
                        continue

                    for fname in os.listdir(archive_zone_dir):
                        fpath = os.path.join(archive_zone_dir, fname)
                        try:
                            mtime = datetime.fromtimestamp(os.path.getmtime(fpath), tz=timezone.utc)
                            # Archive retention: keep for 7 days (168 hours)
                            archive_retention_hours = int(os.environ.get("CACHE_ARCHIVE_RETENTION_HOURS", "168"))
                            archive_cutoff = datetime.now(timezone.utc) - timedelta(hours=archive_retention_hours)
                            if mtime < archive_cutoff:
                                size = os.path.getsize(fpath)
                                os.unlink(fpath)
                                report["deleted_snapshots"] += 1
                                report["deleted_data"] += size
                        except OSError as e:
                            report["errors"].append(f"Error deleting archive entry {fpath}: {str(e)}")

            # Also clean up Redis snapshots
            pattern = f"{self.redis_prefix}:*:snapshot:*"
            snapshot_keys = self.redis_client.keys(pattern)

            for key in snapshot_keys:
                try:
                    snapshot_data = self.redis_client.get(key)
                    if snapshot_data:
                        snapshot = json.loads(snapshot_data)
                        created_at = datetime.fromisoformat(snapshot["created_at"])

                        if created_at < cutoff_time:
                            zone_id = snapshot["zone_id"]
                            version = snapshot["snapshot_version"]

                            # Delete snapshot metadata
                            self.redis_client.delete(key)

                            # Delete compressed data
                            data_key = self._make_key(zone_id, f"data:{version}")
                            self.redis_client.delete(data_key)

                            report["deleted_snapshots"] += 1
                            report["deleted_data"] += snapshot.get("data_size", 0)

                except Exception as e:
                    report["errors"].append(f"Error processing Redis key {key}: {str(e)}")

            # Update metrics
            self.metrics.record_cleanup(report["deleted_snapshots"])

            logger.info(
                f"Cleanup completed: {report['deleted_snapshots']} deleted, "
                f"{report['archived_snapshots']} archived, "
                f"{report['deleted_data']} bytes freed"
            )

        except Exception as e:
            logger.error(f"Error cleaning up old snapshots: {e}")
            report["errors"].append(str(e))

        return report

    def get_metrics(self) -> Dict[str, Any]:
        """Get current cache metrics"""
        return self.metrics.get_all_metrics()

    def get_prometheus_metrics(self) -> str:
        """
        Get metrics in Prometheus text format for /metrics endpoint.
        Exposes cache_hit and cache_mismatch_count as required (checklist item #6).
        """
        m = self.metrics.get_all_metrics()
        lines = []

        # Cache hit/miss metrics
        lines.append("# HELP ecoaims_cache_hit_total Total cache hits")
        lines.append("# TYPE ecoaims_cache_hit_total counter")
        lines.append(f'ecoaims_cache_hit_total {m.get("cache_hits", 0)}')

        lines.append("# HELP ecoaims_cache_miss_total Total cache misses")
        lines.append("# TYPE ecoaims_cache_miss_total counter")
        lines.append(f'ecoaims_cache_miss_total {m.get("cache_misses", 0)}')

        # Cache mismatch count (checklist item #6)
        lines.append("# HELP ecoaims_cache_mismatch_count Total cache mismatches detected")
        lines.append("# TYPE ecoaims_cache_mismatch_count counter")
        lines.append(f'ecoaims_cache_mismatch_count {m.get("cache_mismatches", 0)}')

        # Snapshot metrics
        lines.append("# HELP ecoaims_cache_snapshots_created_total Total snapshots created")
        lines.append("# TYPE ecoaims_cache_snapshots_created_total counter")
        lines.append(f'ecoaims_cache_snapshots_created_total {m.get("snapshots_created", 0)}')

        # Dual-write metrics
        lines.append("# HELP ecoaims_cache_dual_writes_total Total dual-write operations")
        lines.append("# TYPE ecoaims_cache_dual_writes_total counter")
        lines.append(f'ecoaims_cache_dual_writes_total {m.get("dual_writes", 0)}')

        # Reconciliation metrics
        lines.append("# HELP ecoaims_cache_reconciliations_total Total reconciliation runs")
        lines.append("# TYPE ecoaims_cache_reconciliations_total counter")
        lines.append(f'ecoaims_cache_reconciliations_total {m.get("reconciliations", 0)}')

        lines.append("# HELP ecoaims_cache_entries_fixed_total Total entries fixed during reconciliation")
        lines.append("# TYPE ecoaims_cache_entries_fixed_total counter")
        lines.append(f'ecoaims_cache_entries_fixed_total {m.get("entries_fixed", 0)}')

        # Error metrics
        lines.append("# HELP ecoaims_cache_errors_total Total cache errors")
        lines.append("# TYPE ecoaims_cache_errors_total counter")
        lines.append(f'ecoaims_cache_errors_total {m.get("errors", 0)}')

        return "\n".join(lines) + "\n"


class CacheMetrics:
    """Metrics collection for cache operations"""

    def __init__(self):
        self.metrics = {
            "snapshots_created": 0,
            "dual_writes": 0,
            "dual_write_db_success": 0,
            "dual_write_cache_success": 0,
            "cache_hits": 0,
            "cache_misses": 0,
            "cache_mismatches": 0,  # Track SHA256 mismatches (checklist item #6)
            "reconciliations": 0,
            "entries_fixed": 0,
            "cleanups": 0,
            "errors": 0,
            "zone_operations": {}  # Per-zone metrics
        }

    def record_snapshot_created(self, zone_id: str, data_size: int):
        self.metrics["snapshots_created"] += 1
        self._update_zone_metric(zone_id, "snapshots_created", 1)
        self._update_zone_metric(zone_id, "data_size", data_size)

    def record_dual_write(self, zone_id: str, db_success: bool, cache_success: bool):
        self.metrics["dual_writes"] += 1
        if db_success:
            self.metrics["dual_write_db_success"] += 1
        if cache_success:
            self.metrics["dual_write_cache_success"] += 1
        self._update_zone_metric(zone_id, "dual_writes", 1)

    def record_cache_hit(self, zone_id: str, operation: str):
        self.metrics["cache_hits"] += 1
        self._update_zone_metric(zone_id, f"cache_hits_{operation}", 1)

    def record_cache_miss(self, zone_id: str, operation: str):
        self.metrics["cache_misses"] += 1
        self._update_zone_metric(zone_id, f"cache_misses_{operation}", 1)

    def record_cache_mismatch(self, zone_id: str, reason: str):
        """Record a cache mismatch (e.g., SHA256 verification failure)"""
        self.metrics["cache_mismatches"] += 1
        self._update_zone_metric(zone_id, f"cache_mismatches_{reason}", 1)

    def record_reconciliation(self, zone_id: str, fixed_entries: int, mismatches: int):
        self.metrics["reconciliations"] += 1
        self.metrics["entries_fixed"] += fixed_entries
        self._update_zone_metric(zone_id, "reconciliations", 1)
        self._update_zone_metric(zone_id, "entries_fixed", fixed_entries)

    def record_cleanup(self, deleted_count: int):
        self.metrics["cleanups"] += 1

    def record_error(self, zone_id: str, operation: str):
        self.metrics["errors"] += 1
        self._update_zone_metric(zone_id, f"errors_{operation}", 1)

    def _update_zone_metric(self, zone_id: str, metric_name: str, value: int):
        if zone_id not in self.metrics["zone_operations"]:
            self.metrics["zone_operations"][zone_id] = {}

        if metric_name not in self.metrics["zone_operations"][zone_id]:
            self.metrics["zone_operations"][zone_id][metric_name] = 0

        self.metrics["zone_operations"][zone_id][metric_name] += value

    def get_all_metrics(self) -> Dict[str, Any]:
        """Get all metrics with current timestamp"""
        return {
            **self.metrics,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "uptime_seconds": time.time() - getattr(self, "_start_time", time.time())
        }


# Global cache service instance
_cache_service: Optional[CacheService] = None


def get_cache_service() -> CacheService:
    """Get or create global cache service instance"""
    global _cache_service
    if _cache_service is None:
        # Read Redis URL from environment or use default
        import os
        redis_url = os.getenv("REDIS_URL", "redis://localhost:6379")
        redis_prefix = os.getenv("REDIS_PREFIX", "ecoaims:indoor")
        snapshots_dir = os.getenv("CACHE_SNAPSHOTS_DIR")
        _cache_service = CacheService(
            redis_url=redis_url,
            redis_prefix=redis_prefix,
            snapshots_dir=snapshots_dir
        )
    return _cache_service