# Architecture Overview

## System

Oracle Cloud A1 VM (Always Free tier) running Ubuntu 24.04 LTS ARM64 with 2 OCPUs, 12 GB RAM, and a 100 GB boot volume. Hosts a Minecraft Java Edition vanilla server (4 players max, 4 GB RAM) inside Docker, managed by a FastAPI web dashboard.

## Component Diagram

```
Browser / Mobile
       |
       | HTTPS (443)
       v
+------------------+
|      Nginx       |  (reverse proxy, static files, TLS)
+------------------+
       |
       +--- Static frontend (HTML/CSS/JS)
       |
       +--- /api/* --> http://127.0.0.1:8000
                          |
                    +------------+
                    |  FastAPI   |
                    +------------+
                     |          |
          Docker SDK |          | OCI SDK
                     v          v
              +-----------+  +---------------------+
              | Minecraft |  | Oracle Object       |
              | Container |  | Storage (backups)   |
              +-----------+  +---------------------+
```

## Directory Layout

| Directory | Contents |
|-----------|----------|
| `minecraft/` | Docker Compose config, `.env.example` for server version |
| `control-panel/backend/` | FastAPI app: auth, Docker controller, backup engine |
| `control-panel/frontend/` | Single-page dashboard (vanilla HTML/CSS/JS) |
| `backup/` | Shell scripts for cron-based backup automation |
| `recovery/` | Disaster recovery: VM setup, world restore, OCI config |
| `nginx/` | Reverse proxy configuration with HTTPS |
| `docs/` | This file and the recovery checklist |

## Network Ports

| Port | Protocol | Purpose |
|------|----------|---------|
| 22 | TCP | SSH administration |
| 80 | TCP | HTTP redirect to HTTPS + ACME challenges |
| 443 | TCP | HTTPS control panel |
| 25565 | TCP | Minecraft Java server |

Port 8000 (FastAPI) is bound to localhost only and must not be exposed publicly.

## Authentication Flow

1. User submits password via login form
2. Backend verifies against bcrypt hash stored in server `.env`
3. Session cookie set (signed, `SameSite=Lax`, `HttpOnly`)
4. All API requests validated via session or `X-API-Key` header (cron jobs)
5. Login rate-limited to 5 attempts per minute

## Backup Flow

1. Send `save-all` via RCON to flush world data
2. Stop Minecraft container gracefully (120s timeout)
3. Create `.tar.gz` archive of the entire data directory
4. Compute SHA-256 checksum
5. Upload archive and checksum to OCI Object Storage
6. Update `manifests/latest.json` with new backup metadata
7. Apply retention policy (keep last 7 daily backups)
8. Restart Minecraft container

Backups run daily at 03:00 IST via cron, or on-demand from the dashboard.

## Security Boundaries

- **Nginx** is the only public-facing service (ports 80, 443)
- **FastAPI** listens on 127.0.0.1 only; never directly exposed
- **Docker controller** is hardcoded to the `minecraft` container name; exposes only start/stop/restart/status/logs
- **OCI auth** uses Instance Principals (no API keys stored on disk)
- **Passwords** stored as bcrypt hashes; never in plaintext or frontend code
- **CSRF** protection via double-submit token on all state-changing requests
