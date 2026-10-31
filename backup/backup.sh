#!/usr/bin/env bash
# Cron entry: 0 3 * * * /home/ubuntu/backup/backup.sh
set -euo pipefail

LOCK_FILE="/var/lock/minecraft-backup.lock"
LOG_FILE="/var/log/minecraft-backup.log"
API_URL="http://127.0.0.1:8000/api"
ENV_FILE="/home/ubuntu/control-panel/backend/.env"

log() {
    echo "$(date -Iseconds) $1" >> "$LOG_FILE"
}

if [ ! -f "$ENV_FILE" ]; then
    log "ERROR: Environment file not found: $ENV_FILE"
    exit 1
fi

BACKUP_API_KEY=$(grep -E '^BACKUP_API_KEY=' "$ENV_FILE" | cut -d= -f2-)

if [ -z "$BACKUP_API_KEY" ]; then
    log "ERROR: BACKUP_API_KEY not found in $ENV_FILE"
    exit 1
fi

exec 200>"$LOCK_FILE"
if ! flock -n 200; then
    log "Backup already running, skipping"
    exit 0
fi

log "Starting scheduled backup"

HTTP_CODE=$(curl -s -o /tmp/backup-response.json -w "%{http_code}" \
    -X POST "$API_URL/backup" \
    -H "X-API-Key: $BACKUP_API_KEY" \
    -H "Content-Type: application/json")

if [ "$HTTP_CODE" -ne 200 ]; then
    log "ERROR: Backup trigger failed with HTTP $HTTP_CODE"
    cat /tmp/backup-response.json >> "$LOG_FILE" 2>/dev/null
    exit 1
fi

log "Backup triggered, polling for completion"

while true; do
    sleep 30

    STATUS_JSON=$(curl -s "$API_URL/backup/status" \
        -H "X-API-Key: $BACKUP_API_KEY")

    RUNNING=$(echo "$STATUS_JSON" | python3 -c "import sys,json; print(json.load(sys.stdin).get('running', False))")

    if [ "$RUNNING" = "False" ]; then
        ERROR=$(echo "$STATUS_JSON" | python3 -c "import sys,json; print(json.load(sys.stdin).get('error') or '')")
        if [ -n "$ERROR" ]; then
            log "ERROR: Backup failed: $ERROR"
            exit 1
        fi
        break
    fi

    PHASE=$(echo "$STATUS_JSON" | python3 -c "import sys,json; print(json.load(sys.stdin).get('phase', 'unknown'))")
    log "Backup in progress: $PHASE"
done

log "Backup completed successfully"
