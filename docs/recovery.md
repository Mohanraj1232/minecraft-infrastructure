# Disaster Recovery Checklist

Follow these steps if the Oracle VM is reclaimed or lost. All world data is in OCI Object Storage; all code is on GitHub.

## Prerequisites

- Access to Oracle Cloud Console
- SSH private key (`mohan-server.key`)
- GitHub access (for the private repo)

## Steps

### 1. Create a New VM

In Oracle Cloud Console, create a compute instance:

- **Image:** Ubuntu 24.04 LTS
- **Shape:** VM.Standard.A1.Flex (ARM64)
- **OCPUs:** 2
- **Memory:** 12 GB
- **Boot volume:** 100 GB
- **Network:** Public subnet with public IPv4

### 2. Connect via SSH

```bash
ssh -i mohan-server.key ubuntu@NEW_PUBLIC_IP
```

### 3. Run the Install Script

```bash
git clone https://github.com/Mohanraj1232/minecraft-infrastructure.git /home/ubuntu/minecraft-infrastructure
cd /home/ubuntu/minecraft-infrastructure
sudo bash recovery/install.sh
```

This installs Docker, Python, Nginx, sets up symlinks, creates the systemd service, and configures cron.

### 4. Configure OCI Identity

```bash
bash recovery/configure-oci.sh
```

Then in the Oracle Cloud Console:
1. Go to **Identity > Dynamic Groups > MinecraftBackupVMs**
2. Update the matching rule with the new instance OCID
3. Verify the IAM policy still grants access to `mohan-minecraft-backups`

### 5. Create Environment Files

**Minecraft version** (`/home/ubuntu/minecraft/.env`):
```
MC_VERSION=1.21.4
```

**Backend configuration** (`/home/ubuntu/control-panel/backend/.env`):
```
ADMIN_PASSWORD_HASH=<your-bcrypt-hash>
SESSION_SECRET_KEY=<random-string>
SESSION_MAX_AGE=86400
CSRF_SECRET=<random-string>
BACKUP_API_KEY=<random-string>
OCI_NAMESPACE=<your-namespace>
OCI_BUCKET=mohan-minecraft-backups
OCI_COMPARTMENT_ID=<your-compartment-ocid>
MINECRAFT_DATA_DIR=/home/ubuntu/minecraft/data
LOCAL_BACKUP_DIR=/home/ubuntu/backups
```

Generate a password hash: `cd /home/ubuntu/control-panel/backend && .venv/bin/python auth.py yourpassword`

### 6. Restore the Latest Backup

```bash
bash recovery/restore.sh --latest
```

This downloads the most recent verified backup from OCI Object Storage, checks the SHA-256 checksum, and extracts it to the Minecraft data directory.

### 7. Start Minecraft

```bash
cd ~/minecraft
sudo docker compose up -d
sudo docker compose logs -f
```

Wait for "Done" in the logs to confirm the server is ready.

### 8. Start the Control Panel

```bash
sudo systemctl start minecraft-control
sudo systemctl status minecraft-control
```

### 9. Set Up HTTPS

```bash
sudo certbot --nginx -d your-domain.com
```

If no domain is available, access the panel via `http://NEW_PUBLIC_IP` temporarily (update Nginx config to remove the HTTPS redirect).

### 10. Update DNS

If you have a domain, update the A record to point to the new VM's public IP.

Share the new server address with players if the IP changed.

### 11. Verify

- [ ] Minecraft reachable on port 25565
- [ ] Control panel accessible via HTTPS
- [ ] Login works
- [ ] Server start/stop/restart from dashboard
- [ ] Backup triggers successfully
- [ ] Cron job scheduled: `crontab -l`
