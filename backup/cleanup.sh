#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="/home/ubuntu/backups"
MAX_AGE_DAYS=2

if [ ! -d "$BACKUP_DIR" ]; then
    echo "$(date -Iseconds) Backup directory does not exist: $BACKUP_DIR"
    exit 0
fi

find "$BACKUP_DIR" -name "*.tar.gz" -mtime +"$MAX_AGE_DAYS" -delete
find "$BACKUP_DIR" -name "*.sha256" -mtime +"$MAX_AGE_DAYS" -delete

echo "$(date -Iseconds) Local cleanup completed"
