# Phase-4 Implementation: CSV Upload System

## Overview
Phase-4 implements a comprehensive CSV upload system with preview, commit, status tracking, and cancellation capabilities for bulk indoor sensor data ingestion.

## Features Implemented

### ✅ 1. Preview, Commit, Status, Cancel Operations
- **Preview**: Preview CSV data without committing to database
- **Commit**: Commit validated data to database
- **Status**: Track upload job status
- **Cancel**: Cancel ongoing upload operations

### ✅ 2. 20MB/50k Rows Limits
- **File Size**: Maximum 20MB file size
- **Row Count**: Maximum 50,000 rows per file
- **Configurable**: Limits can be adjusted via API parameters

### ✅ 3. Header-first Validation
- **Column Validation**: Validate required columns exist
- **Data Type Checking**: Validate data types and formats
- **Range Validation**: Validate value ranges (temperature, humidity, etc.)

### ✅ 4. Chunked Processing
- **Memory Efficient**: Process CSV in configurable chunks (default: 1000 rows)
- **Progress Tracking**: Track processing progress per chunk
- **Error Isolation**: Errors in one chunk don't affect others

### ✅ 5. Bad Lines Skip with Logging
- **Skip Option**: Configurable bad line skipping (default: True)
- **Error Logging**: Detailed logging of rejected rows
- **Recovery**: Continue processing after bad lines

### ✅ 6. Timeout Default 60s
- **Processing Timeout**: Default 60-second timeout
- **Configurable**: Timeout adjustable per upload
- **Graceful Failure**: Timeout results in clean job failure

### ✅ 7. Rejected CSV Download
- **Download Endpoint**: Download rejected rows as CSV
- **Error Details**: Includes error messages and row data
- **Audit Trail**: Complete record of rejected data

### ✅ 8. Audit Uploader Tracking
- **Uploader ID**: Track who uploaded each file
- **Job History**: Complete job history with timestamps
- **Statistics**: Upload statistics and success rates

## Architecture Components

### 1. Core Services
- **`api/csv_upload_service.py`**: Main CSV upload service
  - File validation and processing
  - Chunked CSV parsing
  - Database operations
  - Job management

### 2. API Layer
- **`api/routes/csv_upload_api.py`**: REST API endpoints
  - 9 comprehensive endpoints
  - File upload with validation
  - Background task support
  - Streaming responses for CSV download

### 3. Data Models
- **CSVUploadJob**: Tracks upload job state and metadata
- **CSVUploadConfig**: Configurable processing parameters
- **CSVUploadStats**: Processing statistics and metrics

## API Endpoints

### 1. Upload CSV File
```
POST /api/v4/csv/upload
```
Upload a CSV file for processing with configurable limits.

**Parameters:**
- `file`: CSV file (multipart/form-data)
- `uploader_id`: Uploader identifier (for audit)
- `max_file_size_mb`: Maximum file size (default: 20)
- `max_rows`: Maximum rows to process (default: 50000)
- `timeout_seconds`: Processing timeout (default: 60)
- `skip_bad_lines`: Skip bad lines (default: True)

### 2. Preview CSV Data
```
POST /api/v4/csv/preview/{job_id}
```
Preview CSV data without committing to database.

**Parameters:**
- `job_id`: Upload job ID
- `sample_rows`: Number of rows to preview (default: 10)

### 3. Commit CSV Data
```
POST /api/v4/csv/commit/{job_id}
```
Commit CSV data to database.

**Parameters:**
- `job_id`: Upload job ID

### 4. Get Upload Status
```
GET /api/v4/csv/status/{job_id}
```
Get status of an upload job.

### 5. Cancel Upload
```
POST /api/v4/csv/cancel/{job_id}
```
Cancel an upload job.

### 6. Download Rejected CSV
```
GET /api/v4/csv/rejected/{job_id}
```
Download rejected rows as CSV file.

### 7. List Upload Jobs
```
GET /api/v4/csv/jobs
```
List all upload jobs with optional filtering.

**Parameters:**
- `status`: Filter by status
- `uploader_id`: Filter by uploader

### 8. Cleanup Old Jobs
```
POST /api/v4/csv/cleanup
```
Clean up old upload jobs and files.

**Parameters:**
- `older_than_hours`: Clean up jobs older than X hours (default: 24)

### 9. Get Upload Statistics
```
GET /api/v4/csv/stats
```
Get CSV upload statistics.

### 10. Health Check
```
GET /api/v4/csv/health
```
Health check for CSV upload service.

## CSV Format Requirements

### Required Columns
```csv
zone_id,timestamp_utc,zone_temp_c,zone_rh_pct
```

### Optional Columns
```csv
co2_ppm,source,ingest_key
```

### Example CSV
```csv
zone_id,timestamp_utc,zone_temp_c,zone_rh_pct,co2_ppm,source
zone_a,2024-01-15T10:30:00Z,22.5,55.0,450.0,sensor_001
zone_b,2024-01-15T10:31:00Z,23.1,52.5,460.0,sensor_002
zone_a,2024-01-15T10:32:00Z,22.8,54.0,455.0,sensor_001
```

## Validation Rules

### 1. Zone ID
- Required field
- Non-empty string
- Trimmed of whitespace

### 2. Timestamp
- Required field
- ISO 8601 format (e.g., 2024-01-15T10:30:00Z)
- Parseable datetime

### 3. Temperature
- Required field
- Numeric value
- Range: -50°C to 100°C

### 4. Humidity
- Required field
- Numeric value
- Range: 0% to 100%

### 5. CO2 (Optional)
- Numeric value if provided
- Range: 300 ppm to 5000 ppm

## Processing Flow

### 1. Upload Phase
```
User Upload → File Validation → Job Creation → Background Preview
```

### 2. Preview Phase
```
CSV Parsing → Header Validation → Sample Validation → Statistics Generation
```

### 3. Commit Phase
```
Chunked Reading → Row Validation → Database Insert → Rejected Row Tracking
```

### 4. Completion Phase
```
Statistics Calculation → File Cleanup → Audit Logging → User Notification
```

## Error Handling

### 1. File Validation Errors
- File too large (> 20MB)
- Invalid CSV format
- Missing required columns

### 2. Data Validation Errors
- Invalid data types
- Value out of range
- Missing required values

### 3. Processing Errors
- Database connection issues
- Timeout during processing
- Memory constraints

### 4. Recovery Strategies
- Bad line skipping (configurable)
- Chunk-level error isolation
- Transaction rollback on failure

## Configuration

### Default Configuration
```python
CSVUploadConfig(
    max_file_size_mb=20,
    max_rows=50000,
    timeout_seconds=60,
    chunk_size=1000,
    skip_bad_lines=True,
    required_columns=["zone_id", "timestamp_utc", "zone_temp_c", "zone_rh_pct"]
)
```

### Environment Variables
```bash
# Upload directory (optional)
CSV_UPLOAD_DIR=.run/uploads

# Thread pool size (optional)
CSV_UPLOAD_THREADS=4
```

## Monitoring & Observability

### 1. Job Status Tracking
- Real-time job status updates
- Processing statistics
- Error tracking

### 2. Performance Metrics
- Processing time per job
- Rows processed per second
- Memory usage

### 3. Audit Logging
- Uploader identification
- File metadata
- Processing outcomes

### 4. Health Monitoring
- Upload directory accessibility
- Thread pool status
- Service availability

## Security Considerations

### 1. File Upload Security
- File size limits
- File type validation
- Malware scanning (recommended)

### 2. Data Validation
- Input sanitization
- SQL injection prevention
- Data type enforcement

### 3. Access Control
- Uploader identification
- Rate limiting (integrated with main app)
- Authentication (follows main app patterns)

### 4. Data Privacy
- No sensitive data in CSV format
- Audit logging of uploader actions
- Secure file storage

## Performance Characteristics

### Expected Performance
- **File Upload**: < 5s for 20MB file
- **Preview Generation**: < 10s for 50k rows
- **Commit Processing**: < 60s for 50k rows
- **Memory Usage**: < 100MB peak

### Scaling Considerations
- **Concurrent Uploads**: Limited by thread pool (default: 4)
- **File Storage**: Local filesystem, can be changed to cloud storage
- **Database**: SQLite with WAL mode for concurrent writes

## Testing

### Unit Tests
```bash
# Run CSV upload service tests
pytest tests/test_csv_upload_service.py -v
```

### Integration Tests
```bash
# Test complete upload flow
python scripts/test_phase4.py
```

### Manual Testing
```bash
# Upload test CSV
curl -X POST http://localhost:8000/api/v4/csv/upload \
  -F "file=@test_data.csv" \
  -F "uploader_id=test_user"

# Check status
curl http://localhost:8000/api/v4/csv/status/{job_id}

# Commit data
curl -X POST http://localhost:8000/api/v4/csv/commit/{job_id}
```

## Deployment

### 1. Prerequisites
- Python 3.8+ with pandas
- FastAPI application running
- SQLite database with indoor readings table

### 2. Integration
```python
# Already integrated in app_factory.py
# CSV upload API is automatically available at /api/v4/csv/*
```

### 3. Directory Setup
```bash
# Upload directory is automatically created
mkdir -p .run/uploads
chmod 755 .run/uploads
```

### 4. Monitoring Setup
- Monitor upload directory disk space
- Set up alerts for failed uploads
- Regular cleanup of old files

## Maintenance

### 1. Regular Tasks
- Monitor upload directory size
- Review failed uploads
- Update validation rules as needed

### 2. Cleanup Operations
```bash
# Manual cleanup via API
curl -X POST http://localhost:8000/api/v4/csv/cleanup?older_than_hours=72
```

### 3. Performance Tuning
- Adjust chunk size based on memory
- Modify thread pool size for concurrency
- Adjust timeout based on expected file sizes

## Troubleshooting

### Common Issues

#### 1. File Upload Fails
- Check file size limits
- Verify CSV format
- Check upload directory permissions

#### 2. Processing Timeout
- Reduce file size
- Increase timeout parameter
- Check database performance

#### 3. Memory Issues
- Reduce chunk size
- Monitor system memory
- Consider streaming processing

#### 4. Database Errors
- Check database connectivity
- Verify table schema
- Check for database locks

### Log Analysis
- Check application logs for error details
- Review rejected CSV for data issues
- Monitor job status endpoints

## Future Enhancements

### 1. Advanced Features
- **Resumable Uploads**: Resume interrupted uploads
- **Batch Processing**: Process multiple files as batch
- **Template Validation**: Validate against CSV templates

### 2. Integration Features
- **Webhook Notifications**: Notify on completion
- **Email Reports**: Send processing reports
- **Dashboard Integration**: Real-time progress in UI

### 3. Performance Improvements
- **Streaming Processing**: Process without full file load
- **Parallel Processing**: Process multiple files concurrently
- **Cloud Storage**: Support for S3/GCS uploads

### 4. Security Enhancements
- **Virus Scanning**: Integrate virus scanning
- **Encryption**: Encrypt files at rest
- **Access Control**: Fine-grained permission system

## Conclusion

Phase-4 CSV upload system provides a robust, secure, and scalable solution for bulk indoor sensor data ingestion. The implementation follows best practices for file upload processing with comprehensive validation, error handling, and audit capabilities.

All requested features have been implemented and integrated with the existing ECO-AIMS architecture, maintaining compatibility with Phase-3 cache system and earlier phases.