"""
API endpoints for Phase-4 CSV upload operations
Features:
- Preview, commit, status, cancel operations
- File upload with validation
- Rejected CSV download
- Audit logging
"""

import os
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, BackgroundTasks
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from typing import Dict, Any, Optional
import logging
from datetime import datetime, timezone, timedelta
import io

from ..database import get_db
from ..csv_upload_service import get_csv_upload_service, CSVUploadService
from ..models import IndoorReading, IndoorReadingRejected

router = APIRouter(prefix="/api/v4/csv", tags=["csv-upload"])
logger = logging.getLogger(__name__)


@router.post("/upload", summary="Upload CSV file for processing")
async def upload_csv(
    file: UploadFile = File(...),
    uploader_id: str = "anonymous",
    background_tasks: BackgroundTasks = None,
    csv_service: CSVUploadService = Depends(get_csv_upload_service),
    max_file_size_mb: Optional[int] = 20,
    max_rows: Optional[int] = 50000,
    timeout_seconds: Optional[int] = 60,
    skip_bad_lines: Optional[bool] = True
):
    """
    Upload a CSV file for processing
    
    Parameters:
    - file: CSV file to upload
    - uploader_id: Identifier for the uploader (for audit)
    - max_file_size_mb: Maximum file size in MB (default: 20)
    - max_rows: Maximum number of rows to process (default: 50000)
    - timeout_seconds: Processing timeout in seconds (default: 60)
    - skip_bad_lines: Whether to skip bad lines (default: True)
    
    Returns: Upload job information
    """
    try:
        # Read file content
        file_content = await file.read()
        
        # Create configuration overrides
        config_overrides = {}
        if max_file_size_mb is not None:
            config_overrides["max_file_size_mb"] = max_file_size_mb
        if max_rows is not None:
            config_overrides["max_rows"] = max_rows
        if timeout_seconds is not None:
            config_overrides["timeout_seconds"] = timeout_seconds
        if skip_bad_lines is not None:
            config_overrides["skip_bad_lines"] = skip_bad_lines
        
        # Create upload job
        job = await csv_service.create_upload_job(
            file_content=file_content,
            filename=file.filename,
            uploader_id=uploader_id,
            config_overrides=config_overrides
        )
        
        # Start preview in background if requested
        if background_tasks:
            background_tasks.add_task(
                csv_service.preview_csv,
                job.job_id,
                sample_rows=10
            )
        
        return {
            "status": "uploaded",
            "job_id": job.job_id,
            "filename": job.filename,
            "file_size": job.file_size,
            "file_hash": job.file_hash,
            "uploader_id": job.uploader_id,
            "created_at": job.created_at.isoformat(),
            "message": "CSV file uploaded successfully. Use job_id for further operations."
        }
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Error uploading CSV: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.post("/preview/{job_id}", summary="Preview CSV data")
async def preview_csv(
    job_id: str,
    sample_rows: int = 10,
    csv_service: CSVUploadService = Depends(get_csv_upload_service)
):
    """
    Preview CSV data without committing to database
    
    Parameters:
    - job_id: Upload job ID
    - sample_rows: Number of rows to include in preview (default: 10)
    
    Returns: Preview data and validation results
    """
    try:
        job = await csv_service.preview_csv(job_id, sample_rows)
        
        return {
            "job_id": job.job_id,
            "status": job.status.value,
            "preview": {
                "sample_rows": job.preview_data,
                "sample_count": len(job.preview_data) if job.preview_data else 0,
                "stats": job.stats.to_dict()
            },
            "validation": {
                "total_rows": job.stats.total_rows,
                "valid_rows": job.stats.valid_rows,
                "rejected_rows": job.stats.rejected_rows,
                "success_rate": job.stats.success_rate
            },
            "updated_at": job.updated_at.isoformat()
        }
        
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error previewing CSV for job {job_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.post("/commit/{job_id}", summary="Commit CSV data to database")
async def commit_csv(
    job_id: str,
    background_tasks: BackgroundTasks = None,
    db: Session = Depends(get_db),
    csv_service: CSVUploadService = Depends(get_csv_upload_service)
):
    """
    Commit CSV data to database
    
    Parameters:
    - job_id: Upload job ID
    
    Returns: Commit results
    """
    try:
        # Commit CSV data
        job = await csv_service.commit_csv(job_id, db_session=db)
        
        return {
            "job_id": job.job_id,
            "status": job.status.value,
            "results": {
                "stats": job.stats.to_dict(),
                "rejected_rows_count": len(job.rejected_rows_data) if job.rejected_rows_data else 0,
                "rejected_csv_available": job.rejected_rows_data is not None and len(job.rejected_rows_data) > 0
            },
            "message": f"CSV data committed successfully. {job.stats.valid_rows} rows inserted, {job.stats.rejected_rows} rows rejected.",
            "updated_at": job.updated_at.isoformat()
        }
        
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except TimeoutError as e:
        raise HTTPException(status_code=408, detail=str(e))
    except Exception as e:
        logger.error(f"Error committing CSV for job {job_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/status/{job_id}", summary="Get upload job status")
async def get_upload_status(
    job_id: str,
    csv_service: CSVUploadService = Depends(get_csv_upload_service)
):
    """
    Get status of a CSV upload job
    
    Parameters:
    - job_id: Upload job ID
    
    Returns: Job status and details
    """
    try:
        job = await csv_service.get_job_status(job_id)
        
        return {
            "job": job.to_dict(),
            "current_time": datetime.now(timezone.utc).isoformat()
        }
        
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error getting status for job {job_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.post("/cancel/{job_id}", summary="Cancel upload job")
async def cancel_upload(
    job_id: str,
    csv_service: CSVUploadService = Depends(get_csv_upload_service)
):
    """
    Cancel a CSV upload job
    
    Parameters:
    - job_id: Upload job ID
    
    Returns: Cancellation confirmation
    """
    try:
        job = await csv_service.cancel_upload(job_id)
        
        return {
            "job_id": job.job_id,
            "status": job.status.value,
            "message": "Upload job cancelled successfully",
            "updated_at": job.updated_at.isoformat()
        }
        
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error cancelling job {job_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/rejected/{job_id}", summary="Download rejected rows as CSV")
async def download_rejected_csv(
    job_id: str,
    csv_service: CSVUploadService = Depends(get_csv_upload_service)
):
    """
    Download rejected rows as CSV file
    
    Parameters:
    - job_id: Upload job ID
    
    Returns: CSV file of rejected rows
    """
    try:
        # Get rejected CSV content
        csv_content = await csv_service.get_rejected_csv(job_id)
        
        if not csv_content:
            raise HTTPException(status_code=404, detail="No rejected rows found for this job")
        
        # Create streaming response
        return StreamingResponse(
            io.BytesIO(csv_content),
            media_type="text/csv",
            headers={
                "Content-Disposition": f"attachment; filename=rejected_rows_{job_id}.csv",
                "Content-Type": "text/csv; charset=utf-8"
            }
        )
        
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error generating rejected CSV for job {job_id}: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/jobs", summary="List all upload jobs")
async def list_upload_jobs(
    status: Optional[str] = None,
    uploader_id: Optional[str] = None,
    csv_service: CSVUploadService = Depends(get_csv_upload_service)
):
    """
    List all CSV upload jobs with optional filtering
    
    Parameters:
    - status: Filter by status (pending, processing, preview_ready, committed, cancelled, failed)
    - uploader_id: Filter by uploader ID
    
    Returns: List of upload jobs
    """
    try:
        jobs = []
        
        for job_id, job in csv_service.jobs.items():
            # Apply filters
            if status and job.status.value != status:
                continue
            if uploader_id and job.uploader_id != uploader_id:
                continue
            
            jobs.append(job.to_dict())
        
        return {
            "jobs": jobs,
            "total_count": len(jobs),
            "filters": {
                "status": status,
                "uploader_id": uploader_id
            },
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error listing upload jobs: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.post("/cleanup", summary="Clean up old upload jobs")
async def cleanup_old_jobs(
    older_than_hours: int = 24,
    csv_service: CSVUploadService = Depends(get_csv_upload_service)
):
    """
    Clean up old upload jobs and files
    
    Parameters:
    - older_than_hours: Clean up jobs older than this many hours (default: 24)
    
    Returns: Cleanup report
    """
    try:
        report = csv_service.cleanup_old_jobs(older_than_hours)
        
        return {
            "cleanup_report": report,
            "message": f"Cleaned up jobs older than {older_than_hours} hours",
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error cleaning up old jobs: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/stats", summary="Get CSV upload statistics")
async def get_upload_stats(
    db: Session = Depends(get_db),
    csv_service: CSVUploadService = Depends(get_csv_upload_service)
):
    """
    Get CSV upload statistics
    
    Returns: Upload statistics
    """
    try:
        # Count total jobs by status
        status_counts = {}
        for job in csv_service.jobs.values():
            status = job.status.value
            status_counts[status] = status_counts.get(status, 0) + 1
        
        # Count total rows in database from CSV uploads
        csv_rows_count = db.query(IndoorReading).filter(
            IndoorReading.source.like("csv_upload%")
        ).count()
        
        # Count rejected rows
        rejected_rows_count = db.query(IndoorReadingRejected).filter(
            IndoorReadingRejected.source == "csv_upload"
        ).count()
        
        # Calculate total file size
        total_file_size = sum(job.file_size for job in csv_service.jobs.values())
        
        return {
            "statistics": {
                "total_jobs": len(csv_service.jobs),
                "jobs_by_status": status_counts,
                "csv_rows_in_database": csv_rows_count,
                "rejected_rows_in_database": rejected_rows_count,
                "total_file_size_bytes": total_file_size,
                "total_file_size_mb": round(total_file_size / (1024 * 1024), 2)
            },
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
    except Exception as e:
        logger.error(f"Error getting upload stats: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")


@router.get("/health", summary="CSV upload service health check")
async def health_check(
    csv_service: CSVUploadService = Depends(get_csv_upload_service)
):
    """
    Health check for CSV upload service
    
    Returns: Service health status
    """
    try:
        # Check if upload directory exists and is writable
        upload_dir = csv_service.upload_dir
        is_writable = upload_dir.exists() and os.access(upload_dir, os.W_OK)
        
        health_status = {
            "status": "healthy",
            "service": "csv_upload",
            "upload_directory": {
                "path": str(upload_dir),
                "exists": upload_dir.exists(),
                "writable": is_writable
            },
            "active_jobs": len(csv_service.jobs),
            "executor_workers": csv_service.executor._max_workers,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        
        if not is_writable:
            health_status["status"] = "degraded"
            health_status["issues"] = ["Upload directory is not writable"]
        
        return health_status
        
    except Exception as e:
        logger.error(f"Error in health check: {e}")
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")