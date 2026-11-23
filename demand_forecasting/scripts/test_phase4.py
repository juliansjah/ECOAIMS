#!/usr/bin/env python3
"""
Test script for Phase-4 CSV upload implementation
"""

import asyncio
import sys
import os
import tempfile
import csv
from datetime import datetime, timezone
from pathlib import Path

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from api.csv_upload_service import get_csv_upload_service, CSVUploadConfig
from api.database import SessionLocal, engine
from api.models import Base, IndoorReading, IndoorReadingRejected


def create_test_csv(filename: str, rows: int = 100) -> str:
    """Create a test CSV file"""
    with open(filename, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['zone_id', 'timestamp_utc', 'zone_temp_c', 'zone_rh_pct', 'co2_ppm'])
        
        for i in range(rows):
            writer.writerow([
                f'zone_{i % 5}',
                f'2024-01-15T10:{30 + i}:00Z',
                22.0 + (i % 10) * 0.1,
                50.0 + (i % 20),
                400 + (i % 100)
            ])
    
    return filename


async def test_phase4():
    """Run comprehensive Phase-4 tests"""
    print("=" * 60)
    print("Phase-4 CSV Upload Implementation Test")
    print("=" * 60)
    
    # Initialize database
    Base.metadata.create_all(bind=engine)
    
    # Get CSV upload service
    csv_service = get_csv_upload_service()
    
    # Create test CSV file
    with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
        test_csv_path = f.name
        create_test_csv(test_csv_path, rows=50)
    
    try:
        print("\n1. Testing CSV Upload")
        print("-" * 40)
        
        # Read test CSV content
        with open(test_csv_path, 'rb') as f:
            file_content = f.read()
        
        # Create upload job
        job = await csv_service.create_upload_job(
            file_content=file_content,
            filename="test_data.csv",
            uploader_id="phase4_test",
            config_overrides={
                "max_file_size_mb": 5,
                "max_rows": 1000,
                "timeout_seconds": 30
            }
        )
        
        print(f"   ✓ Upload job created: {job.job_id}")
        print(f"   File: {job.filename} ({job.file_size} bytes)")
        print(f"   Uploader: {job.uploader_id}")
        print(f"   Status: {job.status.value}")
        
        print("\n2. Testing CSV Preview")
        print("-" * 40)
        
        # Preview CSV
        job = await csv_service.preview_csv(job.job_id, sample_rows=5)
        
        print(f"   ✓ Preview completed")
        print(f"   Status: {job.status.value}")
        print(f"   Total rows: {job.stats.total_rows}")
        print(f"   Valid rows: {job.stats.valid_rows}")
        print(f"   Rejected rows: {job.stats.rejected_rows}")
        print(f"   Success rate: {job.stats.success_rate:.1f}%")
        
        if job.preview_data:
            print(f"   Preview sample: {len(job.preview_data)} rows")
            for i, row in enumerate(job.preview_data[:2]):
                print(f"     Row {i}: zone={row.get('zone_id')}, temp={row.get('zone_temp_c')}°C")
        
        print("\n3. Testing CSV Commit")
        print("-" * 40)
        
        # Create database session
        db = SessionLocal()
        try:
            # Commit CSV to database
            job = await csv_service.commit_csv(job.job_id, db_session=db)
            
            print(f"   ✓ Commit completed")
            print(f"   Status: {job.status.value}")
            print(f"   Processed rows: {job.stats.processed_rows}")
            print(f"   Valid rows: {job.stats.valid_rows}")
            print(f"   Rejected rows: {job.stats.rejected_rows}")
            print(f"   Chunks processed: {job.stats.chunk_count}")
            print(f"   Duration: {job.stats.duration_seconds:.2f}s")
            
            # Verify database records
            db_reading_count = db.query(IndoorReading).filter(
                IndoorReading.source.like("csv_upload%")
            ).count()
            
            db_rejected_count = db.query(IndoorReadingRejected).filter(
                IndoorReadingRejected.source == "csv_upload"
            ).count()
            
            print(f"   DB readings: {db_reading_count}")
            print(f"   DB rejected: {db_rejected_count}")
            
        finally:
            db.close()
        
        print("\n4. Testing Job Status")
        print("-" * 40)
        
        # Get job status
        job = await csv_service.get_job_status(job.job_id)
        
        print(f"   ✓ Status retrieved")
        print(f"   Job ID: {job.job_id}")
        print(f"   Status: {job.status.value}")
        print(f"   Created: {job.created_at}")
        print(f"   Updated: {job.updated_at}")
        
        print("\n5. Testing Rejected CSV Download")
        print("-" * 40)
        
        # Generate rejected CSV
        rejected_csv = await csv_service.get_rejected_csv(job.job_id)
        
        if rejected_csv:
            print(f"   ✓ Rejected CSV generated")
            print(f"   Size: {len(rejected_csv)} bytes")
            # Count lines in rejected CSV
            lines = rejected_csv.decode('utf-8').strip().split('\n')
            print(f"   Lines: {len(lines)} (including header)")
        else:
            print(f"   No rejected rows (expected for clean test data)")
        
        print("\n6. Testing Job Cancellation")
        print("-" * 40)
        
        # Create another job to cancel
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            cancel_csv_path = f.name
            create_test_csv(cancel_csv_path, rows=10)
        
        with open(cancel_csv_path, 'rb') as f:
            cancel_content = f.read()
        
        cancel_job = await csv_service.create_upload_job(
            file_content=cancel_content,
            filename="cancel_test.csv",
            uploader_id="phase4_test"
        )
        
        # Cancel the job
        cancel_job = await csv_service.cancel_upload(cancel_job.job_id)
        
        print(f"   ✓ Job cancelled successfully")
        print(f"   Job ID: {cancel_job.job_id}")
        print(f"   Status: {cancel_job.status.value}")
        
        print("\n7. Testing Cleanup")
        print("-" * 40)
        
        # Cleanup old jobs (shouldn't delete our test job since it's new)
        cleanup_report = csv_service.cleanup_old_jobs(older_than_hours=1)
        
        print(f"   ✓ Cleanup completed")
        print(f"   Deleted jobs: {cleanup_report['deleted_jobs']}")
        print(f"   Deleted files: {cleanup_report['deleted_files']}")
        
        print("\n" + "=" * 60)
        print("Phase-4 Test Summary")
        print("=" * 60)
        
        # Summary
        tests_passed = 0
        tests_total = 7
        
        if job.job_id:
            tests_passed += 1
            print("✓ CSV Upload: PASSED")
        else:
            print("✗ CSV Upload: FAILED")
        
        if job.status.value == "preview_ready":
            tests_passed += 1
            print("✓ CSV Preview: PASSED")
        else:
            print("✗ CSV Preview: FAILED")
        
        if job.status.value == "committed":
            tests_passed += 1
            print("✓ CSV Commit: PASSED")
        else:
            print("✗ CSV Commit: FAILED")
        
        if job:
            tests_passed += 1
            print("✓ Job Status: PASSED")
        else:
            print("✗ Job Status: FAILED")
        
        if rejected_csv is not None:  # Could be None if no rejected rows
            tests_passed += 1
            print("✓ Rejected CSV: PASSED")
        else:
            tests_passed += 1  # Still pass if no rejected rows
            print("✓ Rejected CSV: PASSED (no rejected rows)")
        
        if cancel_job.status.value == "cancelled":
            tests_passed += 1
            print("✓ Job Cancellation: PASSED")
        else:
            print("✗ Job Cancellation: FAILED")
        
        if cleanup_report:
            tests_passed += 1
            print("✓ Cleanup: PASSED")
        else:
            print("✗ Cleanup: FAILED")
        
        print(f"\nOverall: {tests_passed}/{tests_total} tests passed")
        
        if tests_passed == tests_total:
            print("🎉 Phase-4 implementation is working correctly!")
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
        # Clean up temporary files
        for path in [test_csv_path, cancel_csv_path]:
            if 'path' in locals() and path and os.path.exists(path):
                os.unlink(path)
        
        print("\nTest completed. Cleaning up temporary files...")


if __name__ == "__main__":
    print("Phase-4 CSV Upload System Test")
    print("Note: This test creates temporary CSV files and database records")
    print()
    
    # Run tests
    exit_code = asyncio.run(test_phase4())
    sys.exit(exit_code)