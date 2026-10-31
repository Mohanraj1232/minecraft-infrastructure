#!/usr/bin/env bash
set -euo pipefail

BUCKET="mohan-minecraft-backups"

echo "=== OCI CLI Setup and Configuration ==="
echo ""

if ! command -v oci &> /dev/null; then
    echo "[1/3] Installing OCI CLI..."
    bash -c "$(curl -L https://raw.githubusercontent.com/oracle/oci-cli/master/scripts/install/install.sh)" -- --accept-all-defaults
    export PATH="$HOME/bin:$PATH"
    echo ""
    echo "OCI CLI installed. You may need to restart your shell or run:"
    echo "  export PATH=\"\$HOME/bin:\$PATH\""
    echo ""
else
    echo "[1/3] OCI CLI already installed: $(oci --version)"
fi

echo "[2/3] Instance Principal Configuration"
echo ""
echo "  To use Instance Principals, you need to:"
echo ""
echo "  a) Get this VM's instance OCID:"
echo "     curl -s http://169.254.169.254/opc/v2/instance/ -H 'Authorization: Bearer Oracle' | python3 -m json.tool | grep '\"id\"'"
echo ""
echo "  b) Update the Dynamic Group 'MinecraftBackupVMs' in OCI Console:"
echo "     Identity & Security > Dynamic Groups > MinecraftBackupVMs"
echo "     Set the matching rule to:"
echo "       instance.id = '<YOUR_INSTANCE_OCID>'"
echo ""
echo "  c) Verify the IAM policy exists for the dynamic group:"
echo "     Allow dynamic-group MinecraftBackupVMs to read buckets in compartment <name>"
echo "     Allow dynamic-group MinecraftBackupVMs to manage objects in compartment <name>"
echo ""

echo "[3/3] Testing Object Storage connectivity..."
echo ""

if oci os object list \
    --bucket-name "$BUCKET" \
    --auth instance_principal \
    --limit 1 &> /dev/null; then
    echo "SUCCESS: Instance Principal authentication works."
    echo "Bucket '$BUCKET' is accessible."
    echo ""
    echo "Listing backups:"
    oci os object list \
        --bucket-name "$BUCKET" \
        --auth instance_principal \
        --prefix "daily/" \
        --fields "name,size,timeCreated" \
        --output table 2>/dev/null || echo "  (no backups found yet)"
else
    echo "WARNING: Could not access bucket '$BUCKET' via Instance Principals."
    echo ""
    echo "Possible causes:"
    echo "  - Dynamic Group not yet updated with this VM's OCID"
    echo "  - IAM policy not yet created or not yet propagated"
    echo "  - Bucket does not exist yet"
    echo ""
    echo "Complete step 2 above, wait a few minutes for propagation, then re-run this script."
fi

echo ""
echo "=== Configuration Check Complete ==="
