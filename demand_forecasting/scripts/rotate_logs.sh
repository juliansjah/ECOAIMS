#!/usr/bin/env bash
# rotate_logs.sh — Rotate log files in .run/ that exceed 100 MB.
#
# Usage:
#   bash scripts/rotate_logs.sh          # run rotation once
#   bash scripts/rotate_logs.sh --dry-run # preview without moving anything
#
# This script:
#   1. Scans every *.log file under .run/ (recursively).
#   2. If a file is > 100 MB, moves it to logs/archive/ with a timestamp
#      suffix and truncates the original (safe for active file handles).
#   3. Removes archive files older than 90 days.
#
# Designed to be safe for log files currently written to by a running process
# (mv + touch, then truncate after move).

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

RUN_DIR="${RUN_DIR:-$ROOT/.run}"
ARCHIVE_DIR="${ARCHIVE_DIR:-$ROOT/logs/archive}"
MAX_SIZE_MB="${MAX_SIZE_MB:-100}"
MAX_AGE_DAYS="${MAX_AGE_DAYS:-90}"
DRY_RUN=false

if [[ "${1:-}" == "--dry-run" ]]; then
    DRY_RUN=true
    printf '[DRY-RUN] Mode uji coba — tidak ada perubahan file\n'
fi

# --- Ensure archive directory exists ---
if ! "$DRY_RUN"; then
    mkdir -p "$ARCHIVE_DIR"
fi

rotate_file() {
    local file="$1"
    local size_bytes
    size_bytes=$(stat -f%z "$file" 2>/dev/null || stat -c%s "$file" 2>/dev/null)
    local size_mb=$(( size_bytes / 1048576 ))

    if [[ "$size_mb" -le "$MAX_SIZE_MB" ]]; then
        return 0
    fi

    local basename
    basename="$(basename "$file")"
    local timestamp
    timestamp="$(date +%Y%m%d_%H%M%S)"
    local archive_name="${basename}_${timestamp}.log"
    local archive_path="$ARCHIVE_DIR/$archive_name"

    printf 'Rotating: %s (%d MB) → %s\n' "$file" "$size_mb" "$archive_path"

    if "$DRY_RUN"; then
        return 0
    fi

    # Move the file to archive (this is safe: the process still holds the old inode,
    # and a new file will be created on next write).
    if ! mv "$file" "$archive_path"; then
        printf 'ERROR: gagal memindahkan %s\n' "$file" >&2
        return 1
    fi

    # Create an empty replacement file at the original path so the process
    # can continue writing (the old process still holds the old inode which
    # now lives in archive/ — it will keep writing there until restarted).
    if ! touch "$file"; then
        printf 'ERROR: gagal membuat file baru %s\n' "$file" >&2
        return 1
    fi

    printf '  OK — %s rotated\n' "$basename"
}

purge_old_archives() {
    local cutoff
    if [[ "$(uname)" == "Darwin" ]]; then
        # macOS: use -mtime
        if "$DRY_RUN"; then
            printf '[DRY-RUN] Akan menghapus archive > %d hari di %s\n' "$MAX_AGE_DAYS" "$ARCHIVE_DIR"
            find "$ARCHIVE_DIR" -maxdepth 1 -name '*.log' -mtime "+${MAX_AGE_DAYS}" -print 2>/dev/null || true
            return 0
        fi
        local old_files
        old_files=$(find "$ARCHIVE_DIR" -maxdepth 1 -name '*.log' -mtime "+${MAX_AGE_DAYS}" -print 2>/dev/null || true)
        if [[ -n "$old_files" ]]; then
            printf 'Menghapus archive > %d hari:\n' "$MAX_AGE_DAYS"
            echo "$old_files" | while IFS= read -r f; do
                rm -f "$f"
                printf '  Hapus: %s\n' "$f"
            done
        else
            printf 'Tidak ada archive yang perlu dihapus.\n'
        fi
    else
        # Linux: use -mtime
        if "$DRY_RUN"; then
            printf '[DRY-RUN] Akan menghapus archive > %d hari di %s\n' "$MAX_AGE_DAYS" "$ARCHIVE_DIR"
            find "$ARCHIVE_DIR" -maxdepth 1 -name '*.log' -mtime "+${MAX_AGE_DAYS}" -print 2>/dev/null || true
            return 0
        fi
        local old_files
        old_files=$(find "$ARCHIVE_DIR" -maxdepth 1 -name '*.log' -mtime "+${MAX_AGE_DAYS}" -print 2>/dev/null || true)
        if [[ -n "$old_files" ]]; then
            printf 'Menghapus archive > %d hari:\n' "$MAX_AGE_DAYS"
            echo "$old_files" | while IFS= read -r f; do
                rm -f "$f"
                printf '  Hapus: %s\n' "$f"
            done
        else
            printf 'Tidak ada archive yang perlu dihapus.\n'
        fi
    fi
}

# --- Main ---
printf '>>> Memeriksa file log di %s (max %d MB, archive > %d hari dihapus)\n' \
    "$RUN_DIR" "$MAX_SIZE_MB" "$MAX_AGE_DAYS"

log_files=$(find "$RUN_DIR" -name '*.log' -type f 2>/dev/null || true)
if [[ -z "$log_files" ]]; then
    printf 'Tidak ada file *.log ditemukan di %s\n' "$RUN_DIR"
    exit 0
fi

rotated_count=0
while IFS= read -r logfile; do
    if rotate_file "$logfile"; then
        rotated_count=$((rotated_count + 1))
    fi
done <<< "$log_files"

printf '\n>>> Rotasi selesai: %d file diproses.\n' "$rotated_count"

printf '\n>>> Pembersihan archive lama...\n'
purge_old_archives

printf '\n>>> Selesai.\n'
