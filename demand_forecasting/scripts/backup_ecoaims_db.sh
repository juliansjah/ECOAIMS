#!/bin/bash
#
# ECOAIMS Database Vacuum Backup Script
# Performs periodic SQLite VACUUM INTO backup with WAL checkpoint
#
# Usage:
#   ./scripts/backup_ecoaims_db.sh [--dry-run] [--verbose]
#
# Cron Example (daily at 2 AM):
#   0 2 * * * /path/to/ECOAIMS_Adv_BE\ v-4/scripts/backup_ecoaims_db.sh >> /var/log/ecoaims_backup.log 2>&1
#

set -e

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
DB_DIR="$PROJECT_ROOT/.run"
DB_FILE="$DB_DIR/ecoaims.db"
BACKUP_DIR="$DB_DIR/backups"
BACKUP_RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"
DRY_RUN="${DRY_RUN:-0}"
VERBOSE="${VERBOSE:-0}"

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Logging functions
log() {
    echo -e "${BLUE}[$(date '+%Y-%m-%d %H:%M:%S')]${NC} $1"
}

log_success() {
    echo -e "${GREEN}[$(date '+%Y-%m-%d %H:%M:%S')] ✓ $1${NC}"
}

log_warn() {
    echo -e "${YELLOW}[$(date '+%Y-%m-%d %H:%M:%S')] ⚠ $1${NC}"
}

log_error() {
    echo -e "${RED}[$(date '+%Y-%m-%d %H:%M:%S')] ✗ $1${NC}"
}

verbose() {
    if [ "$VERBOSE" = "1" ]; then
        log "  $1"
    fi
}

# Parse arguments
for arg in "$@"; do
    case $arg in
        --dry-run)
            DRY_RUN=1
            shift
            ;;
        --verbose)
            VERBOSE=1
            shift
            ;;
        *)
            log_error "Unknown argument: $arg"
            exit 1
            ;;
    esac
done

if [ "$DRY_RUN" = "1" ]; then
    log_warn "DRY RUN MODE - No files will be modified"
fi

# Check if database exists
if [ ! -f "$DB_FILE" ]; then
    log_error "Database file not found: $DB_FILE"
    exit 1
fi

# Create backup directory
if [ ! -d "$BACKUP_DIR" ]; then
    log "Creating backup directory: $BACKUP_DIR"
    if [ "$DRY_RUN" = "0" ]; then
        mkdir -p "$BACKUP_DIR"
    fi
fi

# Generate backup filename with timestamp
BACKUP_TIMESTAMP=$(date '+%Y%m%d_%H%M%S')
BACKUP_FILE="$BACKUP_DIR/ecoaims.db.backup.$BACKUP_TIMESTAMP"
BACKUP_COMPRESSED="$BACKUP_FILE.gz"

log "Starting backup process"
verbose "Database file: $DB_FILE"
verbose "Backup directory: $BACKUP_DIR"
verbose "Backup file: $BACKUP_FILE"

# Get database size before
DB_SIZE_BEFORE=$(stat -f%z "$DB_FILE" 2>/dev/null || stat -c%s "$DB_FILE" 2>/dev/null || echo "unknown")
verbose "Database size before: $DB_SIZE_BEFORE bytes"

# Check if database is locked
if [ "$DRY_RUN" = "0" ]; then
    log "Checking database connectivity..."
    if ! sqlite3 "$DB_FILE" "SELECT 1;" > /dev/null 2>&1; then
        log_error "Database is locked or inaccessible"
        exit 1
    fi
    verbose "Database is accessible"
fi

# Perform WAL checkpoint
if [ "$DRY_RUN" = "0" ]; then
    log "Performing WAL checkpoint..."
    sqlite3 "$DB_FILE" "PRAGMA wal_checkpoint(RESTART);" || {
        log_warn "WAL checkpoint failed, continuing anyway"
    }
    verbose "WAL checkpoint complete"
fi

# Create backup using VACUUM INTO
log "Creating backup with VACUUM INTO..."
if [ "$DRY_RUN" = "0" ]; then
    # Create temporary backup file first
    TEMP_BACKUP="$BACKUP_FILE.tmp"
    
    if sqlite3 "$DB_FILE" "VACUUM INTO '$TEMP_BACKUP';" 2>/dev/null; then
        # Verify backup integrity
        if sqlite3 "$TEMP_BACKUP" "SELECT COUNT(*) FROM sqlite_master;" > /dev/null 2>&1; then
            mv "$TEMP_BACKUP" "$BACKUP_FILE"
            log_success "Backup created: $BACKUP_FILE"
        else
            rm -f "$TEMP_BACKUP"
            log_error "Backup verification failed"
            exit 1
        fi
    else
        rm -f "$TEMP_BACKUP"
        log_error "VACUUM INTO failed"
        exit 1
    fi
else
    verbose "Would create: $BACKUP_FILE"
fi

# Compress backup
if [ "$DRY_RUN" = "0" ] && [ -f "$BACKUP_FILE" ]; then
    log "Compressing backup..."
    gzip "$BACKUP_FILE" || {
        log_warn "Compression failed, keeping uncompressed backup"
        BACKUP_COMPRESSED="$BACKUP_FILE"
    }
    
    BACKUP_SIZE=$(stat -f%z "$BACKUP_COMPRESSED" 2>/dev/null || stat -c%s "$BACKUP_COMPRESSED" 2>/dev/null || echo "unknown")
    log_success "Backup compressed: $BACKUP_COMPRESSED (size: $BACKUP_SIZE bytes)"
fi

# Get database size after
if [ "$DRY_RUN" = "0" ]; then
    DB_SIZE_AFTER=$(stat -f%z "$DB_FILE" 2>/dev/null || stat -c%s "$DB_FILE" 2>/dev/null || echo "unknown")
    verbose "Database size after: $DB_SIZE_AFTER bytes"
fi

# Clean up old backups
log "Cleaning up old backups (retention: ${BACKUP_RETENTION_DAYS} days)..."
if [ "$DRY_RUN" = "0" ]; then
    CUTOFF_DATE=$(date -d "$BACKUP_RETENTION_DAYS days ago" '+%Y%m%d' 2>/dev/null || date -v-${BACKUP_RETENTION_DAYS}d '+%Y%m%d')
    FOUND_OLD=0
    
    for old_backup in "$BACKUP_DIR"/ecoaims.db.backup.*; do
        if [ -f "$old_backup" ]; then
            # Extract date from filename (format: ecoaims.db.backup.YYYYMMDD_HHMMSS[.gz])
            BACKUP_NAME=$(basename "$old_backup")
            BACKUP_DATE=$(echo "$BACKUP_NAME" | sed 's/ecoaims\.db\.backup\.\([0-9]*\).*/\1/')
            
            if [ "$BACKUP_DATE" -lt "$CUTOFF_DATE" ] 2>/dev/null; then
                verbose "Removing old backup: $BACKUP_NAME"
                rm -f "$old_backup"
                FOUND_OLD=$((FOUND_OLD + 1))
            fi
        fi
    done
    
    if [ $FOUND_OLD -gt 0 ]; then
        log_success "Removed $FOUND_OLD old backup(s)"
    else
        verbose "No old backups to remove"
    fi
else
    verbose "Would clean up backups older than $BACKUP_RETENTION_DAYS days"
fi

# Summary
log "Backup Summary:"
verbose "  Timestamp: $BACKUP_TIMESTAMP"
verbose "  Backup file: $BACKUP_COMPRESSED"
verbose "  Retention days: $BACKUP_RETENTION_DAYS"
verbose "  Dry run: $DRY_RUN"

log_success "Backup process completed successfully"
exit 0
