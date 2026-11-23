"""
CSV Upload Service for Phase-4
Features:
- Preview, commit, status, cancel operations
- 20MB/50k rows limits
- Header-first validation
- Chunked processing
- Bad lines skip with logging
- Timeout default 60s
- Rejected CSV download
- Audit uploader tracking
"""

import csv
import io
import hashlib
import json
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Any, BinaryIO
import asyncio
from concurrent.futures import ThreadPoolExecutor
import logging
from dataclasses import dataclass, asdict
from enum import Enum

from sqlalchemy.orm import Session
import pandas as pd

from .database import SessionLocal
from .models import IndoorReading, IndoorReadingRejected

logger = logging.getLogger(__name__)


class UploadStatus(Enum):
    """Status of CSV upload operations"""
    PENDING = "pending"
    PROCESSING = "processing"
    PREVIEW_READY = "preview_ready"
    COMMITTED = "committed"
    CANCELLED = "cancelled"
    FAILED = "failed"


class ProcessingMode(Enum):
    """Processing mode for CSV upload"""
    PREVIEW = "preview"
    COMMIT = "commit"


@dataclass
class CSVUploadConfig:
    """Configuration for CSV upload processing"""
    max_file_size_mb: int = 20
    max_rows: int = 50000
    timeout_seconds: int = 60
    chunk_size: int = 1000
    skip_bad_lines: bool = True
    required_columns: List[str] = None
    
    def __post_init__(self):
        if self.required_columns is None:
            self.required_columns = ["zone_id", "timestamp_utc", "zone_temp_c", "zone_rh_pct"]


@dataclass
class CSVUploadStats:
    """Statistics for CSV upload processing"""
    total_rows: int = 0
    valid_rows: int = 0
    rejected_rows: int = 0
    processed_rows: int = 0
    chunk_count: int = 0
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    
    @property
    def duration_seconds(self) -> float:
        if self.start_time and self.end_time:
            return (self.end_time - self.start_time).total_seconds()
        return 0.0
    
    @property
    def success_rate(self) -> float:
        if self.total_rows == 0:
            return 0.0
        return (self.valid_rows / self.total_rows) * 100
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_rows": self.total_rows,
            "valid_rows": self.valid_rows,
            "rejected_rows": self.rejected_rows,
            "processed_rows": self.processed_rows,
            "chunk_count": self.chunk_count,
            "success_rate": round(self.success_rate, 2),
            "duration_seconds": round(self.duration_seconds, 2)
        }


@dataclass
class CSVUploadJob:
    """CSV upload job representation"""
    job_id: str
    uploader_id: str
    filename: str
    file_size: int
    file_hash: str
    status: UploadStatus
    config: CSVUploadConfig
    stats: CSVUploadStats
    preview_data: Optional[List[Dict]] = None
    rejected_rows_data: Optional[List[Dict]] = None
    error_message: Optional[str] = None
    created_at: datetime = None
    updated_at: datetime = None
    
    def __post_init__(self):
        if self.created_at is None:
            self.created_at = datetime.now(timezone.utc)
        if self.updated_at is None:
            self.updated_at = self.created_at
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "job_id": self.job_id,
            "uploader_id": self.uploader_id,
            "filename": self.filename,
            "file_size": self.file_size,
            "file_hash": self.file_hash,
            "status": self.status.value,
            "config": asdict(self.config),
            "stats": self.stats.to_dict(),
            "preview_available": self.preview_data is not None and len(self.preview_data) > 0,
            "rejected_rows_available": self.rejected_rows_data is not None and len(self.rejected_rows_data) > 0,
            "error_message": self.error_message,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat()
        }


class CSVUploadService:
    """Main service for CSV upload operations"""
    
    def __init__(self, config: CSVUploadConfig = None):
        self.config = config or CSVUploadConfig()
        self.jobs: Dict[str, CSVUploadJob] = {}
        self.executor = ThreadPoolExecutor(max_workers=4)
        self.upload_dir = Path(".run/uploads")
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        
    def _generate_job_id(self) -> str:
        """Generate unique job ID"""
        return f"csv_upload_{uuid.uuid4().hex[:8]}"
    
    def _calculate_file_hash(self, file_content: bytes) -> str:
        """Calculate SHA256 hash of file content"""
        return hashlib.sha256(file_content).hexdigest()
    
    def _validate_file_size(self, file_size: int) -> Tuple[bool, Optional[str]]:
        """Validate file size against limits"""
        max_bytes = self.config.max_file_size_mb * 1024 * 1024
        if file_size > max_bytes:
            return False, f"File size {file_size} bytes exceeds limit of {max_bytes} bytes ({self.config.max_file_size_mb}MB)"
        return True, None
    
    async def create_upload_job(
        self,
        file_content: bytes,
        filename: str,
        uploader_id: str,
        config_overrides: Optional[Dict] = None
    ) -> CSVUploadJob:
        """
        Create a new CSV upload job
        """
        try:
            # Validate file size
            file_size = len(file_content)
            is_valid, error_msg = self._validate_file_size(file_size)
            if not is_valid:
                raise ValueError(error_msg)
            
            # Calculate file hash
            file_hash = self._calculate_file_hash(file_content)
            
            # Create job configuration
            job_config = CSVUploadConfig()
            if config_overrides:
                for key, value in config_overrides.items():
                    if hasattr(job_config, key):
                        setattr(job_config, key, value)
            
            # Create job
            job_id = self._generate_job_id()
            job = CSVUploadJob(
                job_id=job_id,
                uploader_id=uploader_id,
                filename=filename,
                file_size=file_size,
                file_hash=file_hash,
                status=UploadStatus.PENDING,
                config=job_config,
                stats=CSVUploadStats()
            )
            
            # Store file content
            file_path = self.upload_dir / f"{job_id}_{filename}"
            file_path.write_bytes(file_content)
            
            # Store job
            self.jobs[job_id] = job
            
            logger.info(f"Created CSV upload job {job_id} for file {filename} ({file_size} bytes)")
            return job
            
        except Exception as e:
            logger.error(f"Error creating upload job: {e}")
            raise
    
    async def preview_csv(
        self,
        job_id: str,
        sample_rows: int = 10
    ) -> CSVUploadJob:
        """
        Preview CSV file without committing to database
        """
        job = self.jobs.get(job_id)
        if not job:
            raise ValueError(f"Job {job_id} not found")
        
        if job.status != UploadStatus.PENDING:
            raise ValueError(f"Job {job_id} is not in PENDING state")
        
        try:
            job.status = UploadStatus.PROCESSING
            job.updated_at = datetime.now(timezone.utc)
            
            # Read file
            file_path = self.upload_dir / f"{job_id}_{job.filename}"
            file_content = file_path.read_bytes()
            
            # Process in thread pool
            loop = asyncio.get_event_loop()
            preview_result = await loop.run_in_executor(
                self.executor,
                self._process_csv_preview,
                file_content,
                sample_rows,
                job.config
            )
            
            # Update job with preview data
            job.preview_data = preview_result["preview_rows"]
            job.stats = preview_result["stats"]
            job.stats.end_time = datetime.now(timezone.utc)
            job.status = UploadStatus.PREVIEW_READY
            job.updated_at = datetime.now(timezone.utc)
            
            logger.info(f"Preview ready for job {job_id}: {job.stats.valid_rows} valid rows, {job.stats.rejected_rows} rejected rows")
            return job
            
        except Exception as e:
            job.status = UploadStatus.FAILED
            job.error_message = str(e)
            job.updated_at = datetime.now(timezone.utc)
            logger.error(f"Error previewing CSV for job {job_id}: {e}")
            raise
    
    def _process_csv_preview(
        self,
        file_content: bytes,
        sample_rows: int,
        config: CSVUploadConfig
    ) -> Dict[str, Any]:
        """
        Process CSV for preview (synchronous, runs in thread pool)
        """
        stats = CSVUploadStats(start_time=datetime.now(timezone.utc))
        preview_rows = []
        rejected_rows = []
        
        try:
            # Decode CSV content
            content_str = file_content.decode('utf-8')
            csv_file = io.StringIO(content_str)
            
            # Read with pandas for robust parsing
            df = pd.read_csv(
                csv_file,
                nrows=config.max_rows,
                on_bad_lines='skip' if config.skip_bad_lines else 'error'
            )
            
            stats.total_rows = len(df)
            
            # Validate required columns
            missing_columns = [col for col in config.required_columns if col not in df.columns]
            if missing_columns:
                raise ValueError(f"Missing required columns: {missing_columns}")
            
            # Sample rows for preview
            sample_df = df.head(sample_rows)
            preview_rows = sample_df.to_dict('records')
            
            # Basic validation on sample
            for idx, row in sample_df.iterrows():
                try:
                    self._validate_csv_row(row, config)
                    stats.valid_rows += 1
                except Exception as e:
                    stats.rejected_rows += 1
                    rejected_rows.append({
                        "row_index": idx,
                        "row_data": row.to_dict(),
                        "error": str(e)
                    })
            
            stats.end_time = datetime.now(timezone.utc)
            
            return {
                "preview_rows": preview_rows,
                "stats": stats,
                "rejected_rows": rejected_rows
            }
            
        except Exception as e:
            stats.end_time = datetime.now(timezone.utc)
            raise
    
    def _validate_csv_row(self, row: pd.Series, config: CSVUploadConfig) -> bool:
        """
        Validate a single CSV row
        """
        # Check required columns
        for col in config.required_columns:
            if pd.isna(row.get(col)):
                raise ValueError(f"Missing required column: {col}")
        
        # Validate data types
        try:
            # Zone ID should be string
            zone_id = str(row["zone_id"]).strip()
            if not zone_id:
                raise ValueError("zone_id cannot be empty")
            
            # Timestamp should be parseable
            timestamp_str = str(row["timestamp_utc"]).strip()
            pd.to_datetime(timestamp_str)  # Will raise if invalid
            
            # Temperature should be numeric
            temp = float(row["zone_temp_c"])
            if not (-50 <= temp <= 100):  # Reasonable range for indoor temp
                raise ValueError(f"Temperature {temp}°C out of range (-50 to 100)")
            
            # Humidity should be numeric and in range
            humidity = float(row["zone_rh_pct"])
            if not (0 <= humidity <= 100):
                raise ValueError(f"Humidity {humidity}% out of range (0 to 100)")
            
            # Optional CO2
            if "co2_ppm" in row and not pd.isna(row["co2_ppm"]):
                co2 = float(row["co2_ppm"])
                if not (300 <= co2 <= 5000):  # Reasonable indoor CO2 range
                    raise ValueError(f"CO2 {co2} ppm out of range (300 to 5000)")
            
        except (ValueError, TypeError) as e:
            raise ValueError(f"Validation error: {str(e)}")
        
        return True
    
    async def commit_csv(
        self,
        job_id: str,
        db_session: Optional[Session] = None
    ) -> CSVUploadJob:
        """
        Commit CSV data to database
        """
        job = self.jobs.get(job_id)
        if not job:
            raise ValueError(f"Job {job_id} not found")
        
        if job.status not in [UploadStatus.PREVIEW_READY, UploadStatus.PENDING]:
            raise ValueError(f"Job {job_id} cannot be committed from status {job.status}")
        
        try:
            job.status = UploadStatus.PROCESSING
            job.updated_at = datetime.now(timezone.utc)
            
            # Read file
            file_path = self.upload_dir / f"{job_id}_{job.filename}"
            file_content = file_path.read_bytes()
            
            # Get database session
            if db_session is None:
                db = SessionLocal()
                should_close = True
            else:
                db = db_session
                should_close = False
            
            try:
                # Process in thread pool with timeout
                loop = asyncio.get_event_loop()
                commit_result = await asyncio.wait_for(
                    loop.run_in_executor(
                        self.executor,
                        self._process_csv_commit,
                        file_content,
                        job.config,
                        db
                    ),
                    timeout=job.config.timeout_seconds
                )
                
                # Update job with results
                job.stats = commit_result["stats"]
                job.rejected_rows_data = commit_result["rejected_rows"]
                job.status = UploadStatus.COMMITTED
                job.updated_at = datetime.now(timezone.utc)
                
                logger.info(f"CSV commit completed for job {job_id}: {job.stats.valid_rows} rows committed, {job.stats.rejected_rows} rejected")
                
            finally:
                if should_close:
                    db.close()
            
            return job
            
        except asyncio.TimeoutError:
            job.status = UploadStatus.FAILED
            job.error_message = f"Processing timeout after {job.config.timeout_seconds} seconds"
            job.updated_at = datetime.now(timezone.utc)
            logger.error(f"CSV commit timeout for job {job_id}")
            raise TimeoutError(job.error_message)
            
        except Exception as e:
            job.status = UploadStatus.FAILED
            job.error_message = str(e)
            job.updated_at = datetime.now(timezone.utc)
            logger.error(f"Error committing CSV for job {job_id}: {e}")
            raise
    
    def _process_csv_commit(
        self,
        file_content: bytes,
        config: CSVUploadConfig,
        db: Session
    ) -> Dict[str, Any]:
        """
        Process CSV for commit to database (synchronous, runs in thread pool)
        """
        stats = CSVUploadStats(start_time=datetime.now(timezone.utc))
        rejected_rows = []
        
        try:
            # Decode CSV content
            content_str = file_content.decode('utf-8')
            csv_file = io.StringIO(content_str)
            
            # Read CSV in chunks
            chunk_reader = pd.read_csv(
                csv_file,
                chunksize=config.chunk_size,
                on_bad_lines='skip' if config.skip_bad_lines else 'error'
            )
            
            for chunk_idx, chunk in enumerate(chunk_reader):
                stats.chunk_count += 1
                stats.total_rows += len(chunk)
                
                # Validate required columns
                missing_columns = [col for col in config.required_columns if col not in chunk.columns]
                if missing_columns:
                    raise ValueError(f"Missing required columns in chunk {chunk_idx}: {missing_columns}")
                
                # Process each row in chunk
                valid_readings = []
                rejected_batch = []
                
                for idx, row in chunk.iterrows():
                    global_idx = chunk_idx * config.chunk_size + idx
                    
                    try:
                        # Validate row
                        self._validate_csv_row(row, config)
                        
                        # Create reading object
                        reading = IndoorReading(
                            zone_id=str(row["zone_id"]).strip(),
                            timestamp_utc=pd.to_datetime(row["timestamp_utc"]),
                            zone_temp_c=float(row["zone_temp_c"]),
                            zone_rh_pct=float(row["zone_rh_pct"]),
                            co2_ppm=float(row["co2_ppm"]) if "co2_ppm" in row and not pd.isna(row["co2_ppm"]) else None,
                            source=f"csv_upload_{config.max_file_size_mb}mb",
                            ingest_key=f"csv_{hashlib.md5(str(global_idx).encode()).hexdigest()[:16]}"
                        )
                        valid_readings.append(reading)
                        stats.valid_rows += 1
                        
                    except Exception as e:
                        stats.rejected_rows += 1
                        rejected_batch.append({
                            "row_index": global_idx,
                            "row_data": row.to_dict(),
                            "error": str(e)
                        })
                        
                        # Create rejected record
                        rejected = IndoorReadingRejected(
                            zone_id=str(row.get("zone_id", "")),
                            timestamp_utc=pd.to_datetime(row["timestamp_utc"]) if "timestamp_utc" in row else None,
                            raw_payload=row.to_dict(),
                            reason=str(e),
                            source="csv_upload",
                            ingest_key=f"rejected_csv_{global_idx}"
                        )
                        db.add(rejected)
                
                # Bulk insert valid readings
                if valid_readings:
                    db.bulk_save_objects(valid_readings)
                    db.commit()
                    stats.processed_rows += len(valid_readings)
                
                # Add rejected rows to list
                rejected_rows.extend(rejected_batch)
                
                # Log progress
                if chunk_idx % 5 == 0:  # Log every 5 chunks
                    logger.debug(f"Processed chunk {chunk_idx}: {len(valid_readings)} valid, {len(rejected_batch)} rejected")
            
            stats.end_time = datetime.now(timezone.utc)
            
            return {
                "stats": stats,
                "rejected_rows": rejected_rows
            }
            
        except Exception as e:
            stats.end_time = datetime.now(timezone.utc)
            db.rollback()
            raise
    
    async def cancel_upload(self, job_id: str) -> CSVUploadJob:
        """
        Cancel a CSV upload job
        """
        job = self.jobs.get(job_id)
        if not job:
            raise ValueError(f"Job {job_id} not found")
        
        if job.status in [UploadStatus.COMMITTED, UploadStatus.FAILED, UploadStatus.CANCELLED]:
            raise ValueError(f"Job {job_id} cannot be cancelled from status {job.status}")
        
        job.status = UploadStatus.CANCELLED
        job.updated_at = datetime.now(timezone.utc)
        
        # Clean up file
        file_path = self.upload_dir / f"{job_id}_{job.filename}"
        if file_path.exists():
            file_path.unlink()
        
        logger.info(f"Cancelled CSV upload job {job_id}")
        return job
    
    async def get_job_status(self, job_id: str) -> CSVUploadJob:
        """
        Get status of a CSV upload job
        """
        job = self.jobs.get(job_id)
        if not job:
            raise ValueError(f"Job {job_id} not found")
        
        return job
    
    async def get_rejected_csv(self, job_id: str) -> Optional[bytes]:
        """
        Generate CSV file of rejected rows
        """
        job = self.jobs.get(job_id)
        if not job:
            raise ValueError(f"Job {job_id} not found")
        
        if not job.rejected_rows_data or len(job.rejected_rows_data) == 0:
            return None
        
        try:
            # Create CSV from rejected rows
            output = io.StringIO()
            writer = csv.DictWriter(output, fieldnames=["row_index", "error", "zone_id", "timestamp_utc", "zone_temp_c", "zone_rh_pct", "raw_data"])
            writer.writeheader()
            
            for rejected_row in job.rejected_rows_data:
                row_data = rejected_row["row_data"]
                writer.writerow({
                    "row_index": rejected_row["row_index"],
                    "error": rejected_row["error"],
                    "zone_id": row_data.get("zone_id", ""),
                    "timestamp_utc": row_data.get("timestamp_utc", ""),
                    "zone_temp_c": row_data.get("zone_temp_c", ""),
                    "zone_rh_pct": row_data.get("zone_rh_pct", ""),
                    "raw_data": json.dumps(row_data)
                })
            
            return output.getvalue().encode('utf-8')
            
        except Exception as e:
            logger.error(f"Error generating rejected CSV for job {job_id}: {e}")
            raise
    
    def cleanup_old_jobs(self, older_than_hours: int = 24) -> Dict[str, Any]:
        """
        Clean up old upload jobs and files
        """
        cleanup_report = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "deleted_jobs": 0,
            "deleted_files": 0,
            "errors": []
        }
        
        cutoff_time = datetime.now(timezone.utc) - timedelta(hours=older_than_hours)
        
        # Find jobs to delete
        jobs_to_delete = []
        for job_id, job in self.jobs.items():
            if job.created_at < cutoff_time:
                jobs_to_delete.append(job_id)
        
        # Delete jobs and files
        for job_id in jobs_to_delete:
            try:
                job = self.jobs[job_id]
                
                # Delete file
                file_path = self.upload_dir / f"{job_id}_{job.filename}"
                if file_path.exists():
                    file_path.unlink()
                    cleanup_report["deleted_files"] += 1
                
                # Delete job
                del self.jobs[job_id]
                cleanup_report["deleted_jobs"] += 1
                
            except Exception as e:
                cleanup_report["errors"].append(f"Error cleaning up job {job_id}: {str(e)}")
        
        return cleanup_report


# Global CSV upload service instance
_csv_upload_service: Optional[CSVUploadService] = None

def get_csv_upload_service() -> CSVUploadService:
    """Get or create global CSV upload service instance"""
    global _csv_upload_service
    if _csv_upload_service is None:
        _csv_upload_service = CSVUploadService()
    return _csv_upload_service