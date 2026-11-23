#!/usr/bin/env python3
"""
Test script for Phase-3 implementation
"""

import asyncio
import sys
import os
from datetime import datetime, timezone

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api.cache_service import get_cache_service
from api.database import SessionLocal, engine
from api.models import Base, IndoorReading


async def test_phase3():
    """Run comprehensive Phase-3 tests"""
    print("=" * 60)
    print("Phase-3 Implementation Test")
    print("=" * 60)
    
    # Initialize database
    Base.metadata.create_all(bind=engine)
    
    # Get cache service
    cache = get_cache_service()
    
    # Create test database session
    db = SessionLocal()
    
    try:
        print("\n1. Testing Dual-write Operation")
        print("-" * 40)
        
        # Test data
        reading_data = {
            "zone_id": "test_zone_1",
            "timestamp_utc": datetime.now(timezone.utc),
            "zone_temp_c": 22.5,
            "zone_rh_pct": 55.0,
            "co2_ppm": 450.0,
            "source": "phase3_test",
            "ingest_key": "test_001"
        }
        
        # Perform dual-write
        db_success, cache_success = await cache.dual_write_reading(reading_data, db)
        
        print(f"   Database write: {'✓ SUCCESS' if db_success else '✗ FAILED'}")
        print(f"   Cache write:    {'✓ SUCCESS' if cache_success else '✗ FAILED'}")
        
        # Verify database record
        reading = db.query(IndoorReading).filter_by(zone_id="test_zone_1").first()
        if reading:
            print(f"   DB Record: ID={reading.id}, Temp={reading.zone_temp_c}°C")
        else:
            print("   ✗ No database record found")
        
        print("\n2. Testing Snapshot Creation")
        print("-" * 40)
        
        # Create snapshot
        snapshot = await cache.create_zone_snapshot("test_zone_1", db_session=db)
        
        if snapshot:
            print(f"   ✓ Snapshot created: v{snapshot.snapshot_version}")
            print(f"   Data hash: {snapshot.data_hash[:16]}...")
            print(f"   Data size: {len(snapshot.data_gzip)} bytes (compressed)")
        else:
            print("   ✗ Snapshot creation failed")
        
        print("\n3. Testing Snapshot Retrieval")
        print("-" * 40)
        
        # Retrieve snapshot
        snapshot_data = await cache.get_zone_snapshot("test_zone_1")
        
        if snapshot_data:
            print(f"   ✓ Snapshot retrieved successfully")
            print(f"   Zone: {snapshot_data['zone_id']}")
            print(f"   Readings: {len(snapshot_data['readings'])}")
            print(f"   Metadata: {snapshot_data['metadata']}")
        else:
            print("   ✗ Snapshot retrieval failed")
        
        print("\n4. Testing Reconciliation")
        print("-" * 40)
        
        # Run reconciliation
        report = await cache.reconcile_zone("test_zone_1")
        
        print(f"   ✓ Reconciliation completed")
        print(f"   Cache entries: {report['cache_entries']}")
        print(f"   DB entries: {report['db_entries']}")
        print(f"   Fixed entries: {report['fixed_entries']}")
        print(f"   Mismatches: {len(report['mismatches'])}")
        
        print("\n5. Testing Metrics")
        print("-" * 40)
        
        # Get metrics
        metrics = cache.get_metrics()
        
        print(f"   Snapshots created: {metrics['snapshots_created']}")
        print(f"   Dual writes: {metrics['dual_writes']}")
        print(f"   Cache hits: {metrics['cache_hits']}")
        print(f"   Cache misses: {metrics['cache_misses']}")
        print(f"   Errors: {metrics['errors']}")
        
        print("\n6. Testing Cleanup")
        print("-" * 40)
        
        # Test cleanup (won't actually delete since data is new)
        cleanup_report = await cache.cleanup_old_snapshots(older_than_hours=0.1)  # 6 minutes
        
        print(f"   Cleanup completed")
        print(f"   Deleted snapshots: {cleanup_report['deleted_snapshots']}")
        print(f"   Freed data: {cleanup_report['deleted_data']} bytes")
        
        print("\n" + "=" * 60)
        print("Phase-3 Test Summary")
        print("=" * 60)
        
        # Summary
        tests_passed = 0
        tests_total = 6
        
        if db_success and cache_success:
            tests_passed += 1
            print("✓ Dual-write: PASSED")
        else:
            print("✗ Dual-write: FAILED")
        
        if snapshot:
            tests_passed += 1
            print("✓ Snapshot creation: PASSED")
        else:
            print("✗ Snapshot creation: FAILED")
        
        if snapshot_data:
            tests_passed += 1
            print("✓ Snapshot retrieval: PASSED")
        else:
            print("✗ Snapshot retrieval: FAILED")
        
        if report:
            tests_passed += 1
            print("✓ Reconciliation: PASSED")
        else:
            print("✗ Reconciliation: FAILED")
        
        if metrics:
            tests_passed += 1
            print("✓ Metrics: PASSED")
        else:
            print("✗ Metrics: FAILED")
        
        if cleanup_report:
            tests_passed += 1
            print("✓ Cleanup: PASSED")
        else:
            print("✗ Cleanup: FAILED")
        
        print(f"\nOverall: {tests_passed}/{tests_total} tests passed")
        
        if tests_passed == tests_total:
            print("🎉 Phase-3 implementation is working correctly!")
            return 0
        else:
            print("⚠️  Some tests failed. Check implementation.")
            return 1
            
    except Exception as e:
        print(f"\n❌ Error during testing: {e}")
        import traceback
        traceback.print_exc()
        return 1
        
    finally:
        db.close()
        print("\nTest completed. Cleaning up...")


if __name__ == "__main__":
    # Set Redis URL for testing
    os.environ["REDIS_URL"] = "redis://localhost:6379"
    os.environ["REDIS_PREFIX"] = "ecoaims:test"
    
    print("Note: Ensure Redis is running before testing")
    print("Command: redis-server or brew services start redis")
    print()
    
    # Run tests
    exit_code = asyncio.run(test_phase3())
    sys.exit(exit_code)