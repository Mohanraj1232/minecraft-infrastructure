#!/usr/bin/env bash
set -euo pipefail

# =============================================================================
# OCI Auto-Retry Instance Creation Script
# Retries creating a VM.Standard.A1.Flex instance until capacity is available.
# =============================================================================

# ---------- CONFIGURATION (fill these in) ----------

COMPARTMENT_ID="REPLACE_WITH_YOUR_COMPARTMENT_OCID"
AVAILABILITY_DOMAIN="REPLACE_WITH_YOUR_AD"       # e.g., "Enbl:AP-MUMBAI-1-AD-1"
SUBNET_ID="REPLACE_WITH_YOUR_PUBLIC_SUBNET_OCID"
IMAGE_ID="REPLACE_WITH_UBUNTU_2404_ARM_IMAGE_OCID"
SSH_PUBLIC_KEY_FILE="REPLACE_WITH_PATH_TO_SSH_PUBLIC_KEY"

INSTANCE_NAME="mohan-cloud-server"
SHAPE="VM.Standard.A1.Flex"
OCPUS=3
MEMORY_GB=18
BOOT_VOLUME_GB=100

RETRY_INTERVAL=60   # seconds between attempts

# ---------------------------------------------------

echo "============================================"
echo "  OCI Instance Auto-Retry Script"
echo "============================================"
echo "Shape:    $SHAPE ($OCPUS OCPUs, ${MEMORY_GB}GB RAM)"
echo "Instance: $INSTANCE_NAME"
echo "Retry every ${RETRY_INTERVAL}s until capacity available"
echo "============================================"
echo ""
echo "Press Ctrl+C to stop."
echo ""

ATTEMPT=0

while true; do
    ATTEMPT=$((ATTEMPT + 1))
    TIMESTAMP=$(date "+%Y-%m-%d %H:%M:%S")
    echo "[$TIMESTAMP] Attempt #$ATTEMPT — Creating instance..."

    RESULT=$(oci compute instance launch \
        --compartment-id "$COMPARTMENT_ID" \
        --availability-domain "$AVAILABILITY_DOMAIN" \
        --shape "$SHAPE" \
        --shape-config "{\"ocpus\": $OCPUS, \"memoryInGBs\": $MEMORY_GB}" \
        --display-name "$INSTANCE_NAME" \
        --image-id "$IMAGE_ID" \
        --subnet-id "$SUBNET_ID" \
        --assign-public-ip true \
        --boot-volume-size-in-gbs "$BOOT_VOLUME_GB" \
        --ssh-authorized-keys-file "$SSH_PUBLIC_KEY_FILE" \
        --wait-for-state RUNNING \
        --wait-interval-seconds 30 \
        --max-wait-seconds 600 \
        2>&1) && SUCCESS=true || SUCCESS=false

    if [ "$SUCCESS" = true ]; then
        echo ""
        echo "============================================"
        echo "  INSTANCE CREATED SUCCESSFULLY!"
        echo "============================================"
        echo "$RESULT" | python3 -c "
import sys, json
data = json.load(sys.stdin)
inst = data.get('data', data)
print(f\"Instance ID:  {inst.get('id', 'N/A')}\")
print(f\"Display Name: {inst.get('display-name', 'N/A')}\")
print(f\"State:        {inst.get('lifecycle-state', 'N/A')}\")
" 2>/dev/null || echo "$RESULT"
        echo ""
        echo "Go to OCI Console -> Compute -> Instances to find the public IP."
        echo "Then SSH in with: ssh -i <private-key> ubuntu@<public-ip>"
        break
    else
        if echo "$RESULT" | grep -qi "out of capacity\|Out of host capacity\|capacity"; then
            echo "[$TIMESTAMP] No capacity available. Retrying in ${RETRY_INTERVAL}s..."
        elif echo "$RESULT" | grep -qi "limit\|quota"; then
            echo "[$TIMESTAMP] Service limit reached. Check your tenancy limits."
            echo "$RESULT"
            exit 1
        else
            echo "[$TIMESTAMP] Unexpected error:"
            echo "$RESULT"
            echo "Retrying in ${RETRY_INTERVAL}s..."
        fi
    fi

    sleep "$RETRY_INTERVAL"
done
