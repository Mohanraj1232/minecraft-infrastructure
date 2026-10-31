#!/usr/bin/env bash
set -euo pipefail

NAMESPACE="${OCI_NAMESPACE:-}"
BUCKET="mohan-minecraft-backups"
MINECRAFT_DIR="/home/ubuntu/minecraft"
DATA_DIR="$MINECRAFT_DIR/data"
TEMP_DIR="/home/ubuntu/backups/restore-tmp"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
VERIFY_SCRIPT="$SCRIPT_DIR/../backup/verify.sh"

usage() {
    echo "Usage: $0 --latest | <object-name>"
    echo ""
    echo "Options:"
    echo "  --latest        Restore the most recent backup from OCI"
    echo "  <object-name>   Restore a specific backup by its OCI object name"
    exit 1
}

if [ $# -lt 1 ]; then
    usage
fi

if [ -z "$NAMESPACE" ]; then
    echo "ERROR: OCI_NAMESPACE environment variable is not set"
    echo "Export it or add it to your shell profile:"
    echo "  export OCI_NAMESPACE=your_namespace"
    exit 1
fi

mkdir -p "$TEMP_DIR"

if [ "$1" = "--latest" ]; then
    echo "Fetching latest backup manifest..."
    oci os object get \
        --namespace-name "$NAMESPACE" \
        --bucket-name "$BUCKET" \
        --name "manifests/latest.json" \
        --file "$TEMP_DIR/latest.json" \
        --auth instance_principal

    OBJECT_NAME=$(python3 -c "import json; print(json.load(open('$TEMP_DIR/latest.json'))['object_name'])")
    echo "Latest backup: $OBJECT_NAME"
else
    OBJECT_NAME="$1"
fi

ARCHIVE_BASENAME=$(basename "$OBJECT_NAME")
LOCAL_ARCHIVE="$TEMP_DIR/$ARCHIVE_BASENAME"

echo "Downloading archive: $OBJECT_NAME..."
oci os object get \
    --namespace-name "$NAMESPACE" \
    --bucket-name "$BUCKET" \
    --name "$OBJECT_NAME" \
    --file "$LOCAL_ARCHIVE" \
    --auth instance_principal

echo "Downloading checksum..."
oci os object get \
    --namespace-name "$NAMESPACE" \
    --bucket-name "$BUCKET" \
    --name "${OBJECT_NAME}.sha256" \
    --file "${LOCAL_ARCHIVE}.sha256" \
    --auth instance_principal

echo "Verifying checksum..."
"$VERIFY_SCRIPT" "$LOCAL_ARCHIVE"

echo "Stopping Minecraft..."
cd "$MINECRAFT_DIR"
sudo docker compose stop -t 120 2>/dev/null || true

if [ -d "$DATA_DIR" ]; then
    BACKUP_NAME="${DATA_DIR}.pre-restore.$(date +%Y%m%d%H%M%S)"
    echo "Backing up current data to $BACKUP_NAME..."
    mv "$DATA_DIR" "$BACKUP_NAME"
fi

echo "Extracting archive..."
mkdir -p "$DATA_DIR"
tar -xzf "$LOCAL_ARCHIVE" -C "$MINECRAFT_DIR"

echo "Cleaning up temporary files..."
rm -rf "$TEMP_DIR"

echo ""
echo "=== Restore Complete ==="
echo ""
echo "Start Minecraft with:"
echo "  cd $MINECRAFT_DIR && sudo docker compose up -d"
echo ""
