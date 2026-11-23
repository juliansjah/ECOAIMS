# ECOAIMS Database Backup & Vacuum Documentation

## Overview

This document describes the database backup strategy for ECOAIMS using SQLite's `VACUUM INTO` feature combined with WAL checkpointing.

**Important**: Raw database files should not be used while the application is running. Always use backups created via `VACUUM INTO` to ensure consistency.

## Features

✓ **VACUUM INTO** - Creates clean, consistent database copies  
✓ **WAL Checkpoint** - Ensures all transactions are flushed before backup  
✓ **Compression** - Automatic gzip compression of backups  
✓ **Retention Policy** - Automatic cleanup of old backups (default: 30 days)  
✓ **Dry Run Mode** - Test backups without creating files  
✓ **Verbose Logging** - Detailed operation tracking  

## Installation

### Setup

1. Make the script executable:

```bash
chmod +x scripts/backup_ecoaims_db.sh
```

2. Create backup directory:

```bash
mkdir -p .run/backups
```

## Usage

### Manual Backup

Run a backup immediately:

```bash
./scripts/backup_ecoaims_db.sh
```

With verbose output:

```bash
./scripts/backup_ecoaims_db.sh --verbose
```

Dry run (preview without creating backup):

```bash
./scripts/backup_ecoaims_db.sh --dry-run --verbose
```

### Expected Output

```
[2026-04-22 02:30:15] Starting backup process
[2026-04-22 02:30:15] Checking database connectivity...
[2026-04-22 02:30:15] Performing WAL checkpoint...
[2026-04-22 02:30:15] Creating backup with VACUUM INTO...
[2026-04-22 02:30:16] ✓ Backup created: .run/backups/ecoaims.db.backup.20260422_023015
[2026-04-22 02:30:16] Compressing backup...
[2026-04-22 02:30:16] ✓ Backup compressed: .run/backups/ecoaims.db.backup.20260422_023015.gz (size: 2945280 bytes)
[2026-04-22 02:30:16] Cleaning up old backups (retention: 30 days)...
[2026-04-22 02:30:16] ✓ Backup process completed successfully
```

## Automated Scheduling

### Using Cron (Linux/macOS)

1. Open crontab editor:

```bash
crontab -e
```

2. Add one of the following entries:

**Daily backup at 2 AM:**

```bash
0 2 * * * /full/path/to/ECOAIMS_Adv_BE\ v-4/scripts/backup_ecoaims_db.sh >> /var/log/ecoaims_backup.log 2>&1
```

**Every 6 hours:**

```bash
0 */6 * * * /full/path/to/ECOAIMS_Adv_BE\ v-4/scripts/backup_ecoaims_db.sh >> /var/log/ecoaims_backup.log 2>&1
```

**Every hour:**

```bash
0 * * * * /full/path/to/ECOAIMS_Adv_BE\ v-4/scripts/backup_ecoaims_db.sh >> /var/log/ecoaims_backup.log 2>&1
```

3. Verify cron is running:

```bash
# macOS
launchctl list | grep cron

# Linux
systemctl status cron
```

### Using Cron (with Environment Variables)

For more control, create a cron job with custom retention:

```bash
0 2 * * * export BACKUP_RETENTION_DAYS=60 && /full/path/to/scripts/backup_ecoaims_db.sh >> /var/log/ecoaims_backup.log 2>&1
```

### Using systemd Timer (Linux)

Create `/etc/systemd/system/ecoaims-backup.service`:

```ini
[Unit]
Description=ECOAIMS Database Backup Service
After=network.target

[Service]
Type=oneshot
ExecStart=/full/path/to/scripts/backup_ecoaims_db.sh
StandardOutput=journal
StandardError=journal
User=ecoaims
```

Create `/etc/systemd/system/ecoaims-backup.timer`:

```ini
[Unit]
Description=ECOAIMS Database Backup Timer
Requires=ecoaims-backup.service

[Timer]
OnCalendar=daily
OnCalendar=02:00
Persistent=true

[Install]
WantedBy=timers.target
```

Enable and start:

```bash
sudo systemctl daemon-reload
sudo systemctl enable ecoaims-backup.timer
sudo systemctl start ecoaims-backup.timer
sudo systemctl status ecoaims-backup.timer
```

## Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `BACKUP_RETENTION_DAYS` | `30` | Keep backups for this many days |
| `DRY_RUN` | `0` | If `1`, perform test run without creating files |
| `VERBOSE` | `0` | If `1`, show detailed operation logs |

### Example with Custom Retention

```bash
# Keep backups for 60 days
BACKUP_RETENTION_DAYS=60 ./scripts/backup_ecoaims_db.sh

# Keep backups for 7 days (weekly rotation)
BACKUP_RETENTION_DAYS=7 ./scripts/backup_ecoaims_db.sh
```

## Backup File Management

### Backup Location

Backups are stored in: `.run/backups/`

### Backup File Naming

```
ecoaims.db.backup.YYYYMMDD_HHMMSS.gz
```

Example:
- `ecoaims.db.backup.20260422_023015.gz` - April 22, 2026 at 02:30:15 UTC

### List All Backups

```bash
ls -lh .run/backups/
```

### Backup Size Estimation

A typical backup is 5-10% of the original database size due to VACUUM and compression:

```bash
# Original database
ls -lh .run/ecoaims.db

# Compressed backup  
ls -lh .run/backups/ecoaims.db.backup.*.gz

# Check space usage
du -sh .run/
```

## Restore from Backup

### Quick Restore

```bash
# Stop the application first
systemctl stop ecoaims  # or use your stop method

# Restore from compressed backup
gunzip -c .run/backups/ecoaims.db.backup.20260422_023015.gz > .run/ecoaims.db

# Restart application
systemctl start ecoaims
```

### Verify Restored Database

```bash
# Check integrity
sqlite3 .run/ecoaims.db "PRAGMA integrity_check;"

# Check tables exist
sqlite3 .run/ecoaims.db ".tables"

# Count rows
sqlite3 .run/ecoaims.db << EOF
SELECT 'indoor_readings' as table_name, COUNT(*) as row_count FROM indoor_readings
UNION ALL
SELECT 'indoor_readings_rejected', COUNT(*) FROM indoor_readings_rejected
UNION ALL
SELECT 'indoor_ingest_idempotency', COUNT(*) FROM indoor_ingest_idempotency;
EOF
```

## Database Maintenance

### VACUUM Behavior

The `VACUUM INTO` command:

1. Checkpoints the WAL (Write-Ahead Log)
2. Creates a new clean database file
3. Rebuilds indexes
4. Removes internal fragmentation
5. Does NOT modify the original database

Benefits:
- Reduces file size
- Improves query performance  
- Removes deleted record bloat
- Safe (original DB untouched)

### WAL Checkpoint

Manually checkpoint the WAL log:

```bash
sqlite3 .run/ecoaims.db "PRAGMA wal_checkpoint(RESTART);"
```

Checkpoint modes:
- `PASSIVE` - Don't block writers
- `FULL` - Wait for readers to finish
- `RESTART` - Truncate WAL after checkpoint
- `RESET` - Like RESTART + reset WAL headers

## Monitoring

### Check Backup Script Status

```bash
# View recent backups
ls -lh .run/backups/ | tail -5

# Check script permission
ls -l scripts/backup_ecoaims_db.sh

# Test dry run
./scripts/backup_ecoaims_db.sh --dry-run --verbose
```

### Monitor Cron Execution

```bash
# View cron logs (macOS)
log stream --predicate 'eventMessage contains[cd] "backup_ecoaims"' --level debug

# View cron logs (Linux)
sudo journalctl -u ecoaims-backup.timer
sudo journalctl -u ecoaims-backup.service

# Check log file
tail -f /var/log/ecoaims_backup.log
```

### Database Size Metrics

Monitor size growth over time:

```bash
# Check current size
du -h .run/ecoaims.db .run/ecoaims.db-wal

# Check backup size
du -h .run/backups/

# Total .run directory
du -sh .run/
```

## Troubleshooting

### Script Permission Denied

```bash
chmod +x scripts/backup_ecoaims_db.sh
```

### Database Locked Error

Occurs when application is accessing the database:

```bash
# Wait for current requests to complete
sleep 5

# Or restart the application before backup
systemctl restart ecoaims
```

### Backup Not Created

Check file permissions:

```bash
# Ensure directory is writable
touch .run/backups/test.txt
rm .run/backups/test.txt

# Check disk space
df -h .run/
```

### Cron Not Running

Verify cron service is active:

```bash
# macOS
sudo launchctl list | grep cron

# Linux
sudo systemctl status cron
```

Check script is executable and has correct path:

```bash
# Test script directly
/full/path/to/scripts/backup_ecoaims_db.sh --verbose
```

### Old Backups Not Deleted

Manually remove old backups:

```bash
find .run/backups/ -name "ecoaims.db.backup.*" -mtime +30 -delete

# Or with specific retention
find .run/backups/ -name "ecoaims.db.backup.*" -mtime +60 -delete
```

## Best Practices

1. **Frequency**: Backup at least daily
2. **Retention**: Keep 30+ days of backups  
3. **Testing**: Monthly restore test to verify integrity
4. **Off-site**: Copy backups to external storage weekly
5. **Monitoring**: Alert on failed backups
6. **Documentation**: Document your retention policy

## Example Cron Schedule

```bash
# Keep 30 daily backups + 8 weekly + 12 monthly
# Daily at 2 AM
0 2 * * * /path/to/scripts/backup_ecoaims_db.sh >> /var/log/ecoaims_backup.log 2>&1

# Weekly at 3 AM on Sundays (with 90-day retention)
0 3 * * 0 export BACKUP_RETENTION_DAYS=90 && /path/to/scripts/backup_ecoaims_db.sh >> /var/log/ecoaims_backup.log 2>&1

# Monthly on 1st at 4 AM (keep forever by setting high retention)
0 4 1 * * export BACKUP_RETENTION_DAYS=3650 && /path/to/scripts/backup_ecoaims_db.sh >> /var/log/ecoaims_backup.log 2>&1
```

## References

- [SQLite VACUUM Documentation](https://www.sqlite.org/lang_vacuum.html)
- [SQLite WAL Mode](https://www.sqlite.org/wal.html)
- [crontab Format](https://linux.die.net/man/5/crontab)
- [systemd.timer](https://www.freedesktop.org/software/systemd/man/systemd.timer.html)
