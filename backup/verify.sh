#!/usr/bin/env bash
set -euo pipefail

if [ $# -lt 1 ]; then
    echo "Usage: $0 <archive.tar.gz>"
    exit 1
fi

ARCHIVE="$1"
CHECKSUM_FILE="${ARCHIVE}.sha256"

if [ ! -f "$ARCHIVE" ]; then
    echo "ERROR: Archive not found: $ARCHIVE"
    exit 1
fi

if [ ! -f "$CHECKSUM_FILE" ]; then
    echo "ERROR: Checksum file not found: $CHECKSUM_FILE"
    exit 1
fi

EXPECTED=$(awk '{print $1}' "$CHECKSUM_FILE")
ACTUAL=$(sha256sum "$ARCHIVE" | awk '{print $1}')

if [ "$EXPECTED" = "$ACTUAL" ]; then
    echo "OK: Checksum verified for $ARCHIVE"
    exit 0
else
    echo "FAIL: Checksum mismatch for $ARCHIVE"
    echo "  Expected: $EXPECTED"
    echo "  Actual:   $ACTUAL"
    exit 1
fi
