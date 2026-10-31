#!/usr/bin/env bash
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then
    echo "ERROR: This script must be run as root"
    exit 1
fi

REPO_URL="https://github.com/Mohanraj1232/minecraft-infrastructure.git"
INSTALL_DIR="/home/ubuntu/minecraft-infrastructure"
HOME_DIR="/home/ubuntu"

echo "=== Minecraft Infrastructure Setup ==="
echo ""

echo "[1/9] Updating system packages..."
apt update
apt upgrade -y

echo "[2/9] Installing prerequisites..."
apt install -y \
    curl \
    git \
    python3 \
    python3-pip \
    python3-venv \
    nginx \
    certbot \
    python3-certbot-nginx \
    ca-certificates \
    gnupg \
    lsb-release

echo "[3/9] Installing Docker..."
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc

echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  tee /etc/apt/sources.list.d/docker.list > /dev/null

apt update
apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

systemctl enable --now docker

echo "[4/9] Setting timezone to Asia/Kolkata..."
timedatectl set-timezone Asia/Kolkata

echo "[5/9] Cloning repository..."
if [ -d "$INSTALL_DIR" ]; then
    echo "Repository already exists at $INSTALL_DIR, pulling latest..."
    cd "$INSTALL_DIR" && git pull
else
    git clone "$REPO_URL" "$INSTALL_DIR"
    chown -R ubuntu:ubuntu "$INSTALL_DIR"
fi

echo "[6/9] Creating symlinks..."
for dir in minecraft control-panel backup recovery; do
    target="$INSTALL_DIR/$dir"
    link="$HOME_DIR/$dir"
    if [ -L "$link" ]; then
        rm "$link"
    fi
    if [ -d "$target" ]; then
        ln -sf "$target" "$link"
        chown -h ubuntu:ubuntu "$link"
    fi
done

mkdir -p "$HOME_DIR/backups"
chown ubuntu:ubuntu "$HOME_DIR/backups"

echo "[7/9] Setting up Python environment..."
sudo -u ubuntu python3 -m venv "$HOME_DIR/control-panel/backend/.venv"
sudo -u ubuntu "$HOME_DIR/control-panel/backend/.venv/bin/pip" install --upgrade pip
sudo -u ubuntu "$HOME_DIR/control-panel/backend/.venv/bin/pip" install -r "$HOME_DIR/control-panel/backend/requirements.txt"

echo "[8/9] Configuring Nginx..."
cp "$INSTALL_DIR/nginx/minecraft-control.conf" /etc/nginx/sites-available/minecraft-control.conf
ln -sf /etc/nginx/sites-available/minecraft-control.conf /etc/nginx/sites-enabled/minecraft-control.conf
rm -f /etc/nginx/sites-enabled/default

nginx -t && systemctl reload nginx

echo "[9/9] Creating systemd service and cron job..."

cat > /etc/systemd/system/minecraft-control.service << 'UNIT'
[Unit]
Description=Minecraft Control Panel
After=network.target docker.service
Requires=docker.service

[Service]
Type=simple
User=ubuntu
Group=ubuntu
WorkingDirectory=/home/ubuntu/control-panel/backend
Environment=PATH=/home/ubuntu/control-panel/backend/.venv/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=/home/ubuntu/control-panel/backend/.venv/bin/uvicorn main:app --host 127.0.0.1 --port 8000
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT

systemctl daemon-reload
systemctl enable minecraft-control.service

CRON_LINE="0 3 * * * /home/ubuntu/backup/backup.sh"
(crontab -u ubuntu -l 2>/dev/null | grep -v "backup.sh"; echo "$CRON_LINE") | crontab -u ubuntu -

echo ""
echo "=== Installation Complete ==="
echo ""
echo "Next steps:"
echo "  1. Run recovery/configure-oci.sh to set up OCI CLI"
echo "  2. Create /home/ubuntu/minecraft/.env with MC_VERSION"
echo "  3. Create /home/ubuntu/control-panel/backend/.env (see .env.example)"
echo "  4. Run recovery/restore.sh --latest to restore the world (if applicable)"
echo "  5. Set up HTTPS: sudo certbot --nginx -d YOUR_DOMAIN"
echo "  6. Start the control panel: sudo systemctl start minecraft-control"
echo "  7. Start Minecraft: cd ~/minecraft && sudo docker compose up -d"
echo ""
