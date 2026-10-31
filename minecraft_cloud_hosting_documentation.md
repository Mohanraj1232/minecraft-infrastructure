# Minecraft Cloud Hosting -- Complete Technical Documentation

**Project:** Mohanraj's Personal Minecraft Hosting Infrastructure\
**Cloud Provider:** Oracle Cloud Infrastructure (OCI)\
**Server:** Minecraft Java Edition -- Vanilla\
**Operating System:** Ubuntu 24.04 LTS ARM64\
**Architecture:** Docker + FastAPI + GitHub + Oracle Object Storage\
**Backup Strategy:** Hybrid automated and manual backups\
**Recovery Strategy:** New VM deployment and world restoration

------------------------------------------------------------------------

# 1. Project Overview

## 1.1 Objective

The objective is to build a personal Minecraft multiplayer server using
Oracle Cloud Always Free resources.

The infrastructure will support a maximum of four players and provide a
password-protected web dashboard to manage the Minecraft server.

The system will also include an automated backup and disaster recovery
mechanism.

The user should be able to:

-   Start Minecraft from a web browser.
-   Stop Minecraft without stopping the Oracle VM.
-   Restart Minecraft.
-   View server status.
-   View recent server logs.
-   Trigger backups manually.
-   Run backups automatically every day.
-   View backup history.
-   Restore previous Minecraft worlds.
-   Recover the complete Minecraft infrastructure if Oracle reclaims the
    VM.

## 1.2 Core design principle

The Oracle VM will remain running while Minecraft can independently be
started or stopped.

The control panel and backup automation will continue running even when
Minecraft is stopped.

The Minecraft world will be stored separately in Oracle Object Storage
through automated backups.

# 2. Final Infrastructure Configuration

## 2.1 Oracle Cloud VM

  Configuration      Value
  ------------------ ----------------------
  Instance name      mohan-cloud-server
  Compute shape      VM.Standard.A1.Flex
  Architecture       ARM64 / AArch64
  Operating system   Ubuntu 24.04 LTS
  OCPUs              2
  Memory             12 GB
  Boot volume        100 GB
  Network            Public subnet
  Public IP          Assigned public IPv4
  VM availability    Normally running

The selected compute allocation is within Oracle's Always Free A1
allocation, subject to the account's available resources and current
eligibility.

The compute instance must be created in the tenancy's home region.
Always Free capacity is not guaranteed to be available at the time of
creation.

## 2.2 Minecraft configuration

  Configuration          Value
  ---------------------- -------------------
  Edition                Java Edition
  Server software        Vanilla
  Maximum players        4
  RAM allocation         4 GB
  View distance          12 chunks
  Simulation distance    6 chunks
  Server port            25565
  Online mode            FALSE (requested)
  Container technology   Docker
  World persistence      Docker bind mount

**Important:** The exact Minecraft version has not yet been confirmed.
Select and pin the same version for all four players before creating the
world.

Do not permanently use `LATEST`, because an automatic version change
could cause compatibility problems.

# 3. Overall System Architecture

The infrastructure consists of five major components:

1.  Oracle Ubuntu VM.
2.  Minecraft Docker container.
3.  Minecraft Control Panel.
4.  Hybrid backup infrastructure.
5.  Disaster recovery infrastructure.

## 3.1 Architecture diagram

``` text
Browser / Mobile
       |
       | HTTPS
       v
Nginx Reverse Proxy
       |
       v
FastAPI Backend
       |
       +---------------------------+
       |                           |
       v                           v
Minecraft Controller          Backup Engine
       |                           |
       v                           v
Docker Engine                Archive Generator
       |                           |
       v                           v
Minecraft Server                 OCI SDK
                                    |
                                    v
                            Oracle Object Storage

Additional infrastructure:

GitHub:
- Server configuration
- Docker Compose files
- Backend source code
- Frontend source code
- Backup scripts
- Recovery scripts
```

The control panel and Minecraft server will run on the same Oracle VM.

# 4. Minecraft Docker Configuration

## 4.1 Why Docker?

Docker will manage the Minecraft server independently of the Ubuntu
operating system.

Benefits:

-   Easy start and stop operations.
-   Persistent world storage.
-   Simple upgrades.
-   Easy configuration management.
-   Easy backup and restoration.
-   Isolation from other applications.

## 4.2 Project directory structure

``` text
/home/ubuntu/
|
+-- minecraft/
|   |
|   +-- compose.yaml
|   +-- .env
|   |
|   +-- data/
|       |
|       +-- world/
|       +-- server.properties
|       +-- whitelist.json
|       +-- ops.json
|
+-- control-panel/
|
+-- backup/
|
+-- backups/
|
+-- recovery/
```

## 4.3 Docker Compose configuration

File: `~/minecraft/compose.yaml`

``` yaml
services:
  minecraft:
    image: itzg/minecraft-server:latest
    container_name: minecraft

    restart: unless-stopped

    stop_grace_period: 2m

    ports:
      - "25565:25565"

    environment:
      EULA: "TRUE"
      TYPE: "VANILLA"
      VERSION: "${MC_VERSION}"

      MEMORY: "4G"

      MAX_PLAYERS: "4"

      ONLINE_MODE: "FALSE"

      SEED: "${MC_SEED}"

      VIEW_DISTANCE: "12"
      SIMULATION_DISTANCE: "6"

    volumes:
      - ./data:/data
```

The image tag should eventually be pinned to a tested version or digest
rather than relying indefinitely on `latest`.

## 4.4 Minecraft version configuration

File: `~/minecraft/.env`

``` dotenv
MC_VERSION=REPLACE_WITH_CONFIRMED_VERSION
MC_SEED=
```

The exact version will be selected before deployment.

Keep `.env` private and do not commit secrets or sensitive environment
variables to GitHub.

## 4.5 Minecraft RAM allocation

Initial allocation:

``` text
MEMORY=4G
```

The VM has 12 GB total RAM.

The remaining memory is reserved for:

-   Ubuntu.
-   Docker.
-   Control panel.
-   Backup processes.
-   Operating system cache.
-   Other services added later.

Monitor actual memory usage before increasing Minecraft's allocation.

## 4.6 Start and stop commands

Start Minecraft:

``` bash
cd ~/minecraft
sudo docker compose up -d
```

Stop Minecraft:

``` bash
cd ~/minecraft
sudo docker compose stop -t 120
```

Restart Minecraft:

``` bash
cd ~/minecraft
sudo docker compose restart
```

Check status:

``` bash
sudo docker compose ps
```

View logs:

``` bash
sudo docker compose logs -f
```

The control panel will invoke equivalent restricted operations.

## 4.7 World storage

Minecraft files will be stored at:

``` text
/home/ubuntu/minecraft/data/
```

This directory must not be deleted when stopping or recreating the
Docker container.

The Docker volume mapping ensures that the world remains on the host
disk independently of the container lifecycle.

# 5. Minecraft Security Configuration

## 5.1 Online mode

The requested configuration is:

``` properties
online-mode=false
```

This disables normal Mojang/Microsoft account authentication by the
server.

**Security warning:** Offline mode allows a connecting player to
impersonate another username, including a friend or administrator.

A whitelist alone does not completely prevent this problem because
offline-mode player identities are derived from usernames rather than
authenticated account identities.

Recommended protection:

-   Prefer `online-mode=true` for a public internet server.
-   If offline mode is retained, use a private VPN such as WireGuard or
    Tailscale.
-   Avoid granting OP permissions.
-   Keep the Minecraft port inaccessible to the general internet where
    possible.
-   Use a whitelist as an additional access restriction, not as
    authentication.

For a public server, online mode is strongly recommended.

## 5.2 Whitelist

Enable whitelist in `server.properties`:

``` properties
white-list=true
```

The whitelist can be managed through Minecraft commands or the server's
whitelist file.

## 5.3 Firewall ports

  Port    Protocol   Purpose
  ------- ---------- ---------------------------------
  22      TCP        SSH
  80      TCP        HTTP / certificate verification
  443     TCP        HTTPS control panel
  25565   TCP        Minecraft Java server

Port 8000 must not be exposed publicly.

The FastAPI service should be accessible only through Nginx or a local
interface.

For offline mode, Minecraft access should preferably be through a VPN
rather than unrestricted public ingress.

# 6. Minecraft Control Panel

## 6.1 Objective

Create a lightweight, password-protected website to manage the Minecraft
server.

The website will be hosted on the same Oracle VM.

No SSH private key will be required by the website.

## 6.2 Technology stack

  Component              Technology
  ---------------------- --------------------------------
  Frontend               HTML, CSS, JavaScript
  Backend                Python FastAPI
  Authentication         Secure password-based sessions
  Reverse proxy          Nginx
  HTTPS                  Let's Encrypt
  Container management   Restricted Docker controller
  Cloud storage          Oracle Object Storage

## 6.3 Control panel features

### Dashboard

Display:

-   Minecraft server status.
-   VM status where available.
-   Minecraft version.
-   Maximum players.
-   Current online player count.
-   Server uptime.
-   Last successful backup.
-   Backup storage usage.

### Server management

Buttons:

1.  START SERVER
2.  STOP SERVER
3.  RESTART SERVER
4.  VIEW STATUS
5.  VIEW LOGS

### Backup management

Buttons:

1.  BACKUP NOW
2.  VIEW BACKUPS
3.  RESTORE BACKUP
4.  DELETE BACKUP
5.  VIEW BACKUP HISTORY

### Authentication

The website must require authentication.

Security requirements:

-   Password hashes rather than plaintext passwords.
-   Secure session cookies.
-   HTTPS.
-   Login rate limiting.
-   CSRF protection.
-   Session expiration.
-   No credentials in frontend JavaScript.
-   No sensitive credentials in GitHub.

# 7. How the Website Communicates With Docker

## 7.1 Communication mechanism

Docker exposes a local Unix socket:

``` text
/var/run/docker.sock
```

This socket allows local applications to communicate with Docker Engine.

However, Docker socket access effectively provides root-level control
over the host in many configurations.

We must not expose the socket through a public TCP endpoint or give
unrestricted access to the FastAPI process.

## 7.2 Recommended secure architecture

Use a restricted host-side controller.

``` text
Browser
   |
   v
Nginx
   |
   v
FastAPI Backend
   |
   | Restricted predefined actions
   v
Host-side Minecraft Controller
   |
   v
Docker Engine
   |
   v
Minecraft Container
```

The controller will expose only predefined operations:

``` python
start_minecraft()
stop_minecraft()
restart_minecraft()
get_status()
get_logs()
```

The controller must not accept arbitrary shell commands or arbitrary
Docker container names.

A practical implementation can use root-owned wrapper scripts and
narrowly restricted sudo permissions or dedicated systemd services.

The FastAPI service account must not be added to the unrestricted Docker
group.

## 7.3 Example Docker Python SDK commands

The following illustrates how local Docker communication works:

``` python
import docker

client = docker.from_env()

minecraft = client.containers.get("minecraft")

minecraft.start()

minecraft.stop(timeout=120)

print(minecraft.status)
```

This example is for trusted local administration. It should not be
exposed directly as an unrestricted web API.

## 7.4 SSH key usage

SSH is only needed for initial server administration and emergency
maintenance.

The website does not use:

-   SSH private keys.
-   SSH passwords.
-   Remote SSH commands.

All normal Minecraft operations occur locally on the Oracle VM.

# 8. Hybrid Backup Architecture

## 8.1 Objective

Protect the Minecraft world independently of the Oracle compute
instance.

If Oracle reclaims or terminates the VM, the world must still be
recoverable.

## 8.2 Backup destinations

Two separate storage systems will be used.

### GitHub

Private repository containing:

-   Docker Compose configuration.
-   Minecraft configuration.
-   Control panel source code.
-   Backup scripts.
-   Restore scripts.
-   Recovery instructions.
-   Installation instructions.

The actual Minecraft world will not be stored in Git.

### Oracle Object Storage

Private bucket:

``` text
mohan-minecraft-backups
```

Stores:

-   Complete Minecraft world archives.
-   Player data.
-   Minecraft configurations.
-   Backup manifests.
-   SHA-256 checksums.

## 8.3 Object Storage object naming

Oracle Object Storage uses object names rather than traditional
directories.

We will organize object names as follows:

``` text
mohan-minecraft-backups/
|
+-- daily/
|   |
|   +-- 2026/10/31/
|   |   +-- minecraft-20261031-030000.tar.gz
|   |   +-- minecraft-20261031-030000.sha256
|   |
|   +-- 2026/11/01/
|       +-- minecraft-20261101-030000.tar.gz
|       +-- minecraft-20261101-030000.sha256
|
+-- manifests/
    |
    +-- latest.json
```

The latest manifest identifies the most recent successfully uploaded and
verified backup.

It is preferable to maintain a manifest pointing to the latest archive
rather than uploading another full duplicate archive.

## 8.4 Backup retention

Initial policy:

-   Seven daily full backups.
-   One latest-backup manifest.
-   Old backups removed only after a new backup succeeds and verifies.

Oracle Always Free provides a limited combined Object and Archive
Storage allowance. The exact current allowance and eligibility must be
verified in the tenancy before deployment.

Therefore, seven backups are conditional on their combined size fitting
within the available allocation.

Example:

  Compressed backup size     Seven copies
  ------------------------ --------------
  500 MB                           3.5 GB
  1 GB                               7 GB
  2 GB                              14 GB
  3 GB                              21 GB

We must monitor storage usage and reduce retention if required.

# 9. Backup Process

## 9.1 Backup frequency

Automatic backup schedule:

``` text
Every day at 03:00 AM
Time zone: Asia/Kolkata
```

Manual backup:

``` text
Triggered from the Control Panel.
```

Both methods will use the same backup engine.

## 9.2 Backup workflow

1.  Receive backup request.
2.  Verify authentication.
3.  Acquire a backup lock.
4.  Check Minecraft container status.
5.  Save Minecraft world.
6.  Stop Minecraft gracefully if it was running.
7.  Create a compressed archive.
8.  Generate SHA-256 checksum.
9.  Upload archive to Object Storage.
10. Verify uploaded object and checksum.
11. Update latest-backup manifest.
12. Apply retention policy.
13. Restart Minecraft if it was running before backup.
14. Record backup result.

If Minecraft was already stopped before backup, the backup process must
not start it unnecessarily.

If an upload fails, the previous successful backups must remain
untouched.

Minecraft must be restarted even when the backup process fails, provided
it was running before the backup began.

## 9.3 Backup contents

We will archive the complete Minecraft data directory:

``` text
/home/ubuntu/minecraft/data/
```

This captures:

-   World files.
-   Nether and End dimension data.
-   Player inventories and player data.
-   Advancements.
-   Statistics.
-   Server properties.
-   Whitelist.
-   Operator configuration.
-   Banned player and IP configuration.
-   Logs and other server data.

Backing up the complete data directory reduces the risk of forgetting an
important file.

## 9.4 Why stop Minecraft before archiving?

Minecraft continuously modifies world files.

Copying an active world without a coordinated snapshot can produce an
inconsistent backup.

Our initial implementation will use the reliable method:

1.  Save world changes.
2.  Gracefully stop the container.
3.  Archive the data directory.
4.  Upload the archive.
5.  Restart Minecraft.

This creates a brief interruption for players.

Online snapshot-based backups can be considered later to reduce
downtime.

## 9.5 Backup archive example

``` bash
tar -czf minecraft-backup.tar.gz data/
```

Checksum:

``` bash
sha256sum minecraft-backup.tar.gz
```

The actual backup script will use timestamped names and error handling.

# 10. OCI Authentication for Backup Uploads

## 10.1 Instance Principals

The VM will authenticate with Oracle Object Storage using OCI Instance
Principals.

This avoids storing an OCI API private key in the application.

The VM receives permission through:

-   IAM Dynamic Groups.
-   IAM Policies.
-   Instance Principal authentication.

## 10.2 Dynamic Group

Create a Dynamic Group named:

``` text
MinecraftBackupVMs
```

Prefer matching the exact Minecraft VM using its instance OCID.

Conceptual matching rule:

``` text
ALL {
  instance.id = 'YOUR_INSTANCE_OCID'
}
```

## 10.3 IAM policy

Create an appropriately scoped policy for the bucket.

Example policy intent:

``` text
Allow dynamic-group MinecraftBackupVMs
to read buckets in compartment Minecraft
where target.bucket.name = 'mohan-minecraft-backups'

Allow dynamic-group MinecraftBackupVMs
to manage objects in compartment Minecraft
where target.bucket.name = 'mohan-minecraft-backups'
```

The policy should be scoped to the correct compartment and bucket.

The first rule allows bucket reading, and the second provides the
required object operations.

The exact compartment name and IAM syntax must be verified against the
tenancy configuration before deployment.

## 10.4 Python SDK authentication

Conceptual implementation:

``` python
import oci

signer = (
    oci.auth.signers
    .InstancePrincipalsSecurityTokenSigner()
)

client = oci.object_storage.ObjectStorageClient(
    config={},
    signer=signer
)
```

The application will also need the Object Storage namespace, region and
bucket name.

These values should be stored in protected server-side configuration.

The SDK will handle authentication through the instance identity.

# 11. Automatic Backup Scheduling

## 11.1 Scheduler

Use Ubuntu's cron service or a systemd timer.

The scheduler must run independently of the Minecraft container.

Example cron configuration:

``` cron
0 3 * * * /usr/local/bin/minecraft-backup
```

The server time zone must be configured as:

``` text
Asia/Kolkata
```

Check time zone:

``` bash
timedatectl
```

Set time zone:

``` bash
sudo timedatectl set-timezone Asia/Kolkata
```

## 11.2 Manual backup API

The control panel will provide an authenticated endpoint:

``` http
POST /api/backup
```

The backend will:

-   Validate the logged-in session.
-   Check whether another backup is active.
-   Trigger the backup service.
-   Return a job identifier.
-   Provide backup progress through a status endpoint.

Example:

``` http
GET /api/backup/status
```

The browser should poll this endpoint to display progress.

## 11.3 Backup lock

Only one backup operation may run at a time.

A lock file or equivalent system-level lock will prevent:

-   Two manual backups.
-   Manual and automatic backups running together.
-   Multiple restore and backup operations conflicting.

Example lock location:

``` text
/var/lock/minecraft-backup.lock
```

# 12. Control Panel API Design

Initial API design:

  Method   Endpoint             Purpose
  -------- -------------------- -------------------------
  POST     /api/login           Authenticate user
  POST     /api/logout          End session
  GET      /api/status          Minecraft status
  POST     /api/start           Start Minecraft
  POST     /api/stop            Stop Minecraft
  POST     /api/restart         Restart Minecraft
  GET      /api/logs            Recent logs
  POST     /api/backup          Start manual backup
  GET      /api/backup/status   Backup progress
  GET      /api/backups         List backup history
  POST     /api/restore         Restore selected backup
  DELETE   /api/backups/{id}    Delete selected backup

All endpoints except login must require authentication.

Destructive actions must require CSRF protection and confirmation.

Restore and deletion must use stronger confirmation than ordinary
start/stop actions.

# 13. Nginx and HTTPS

## 13.1 Purpose

Nginx will serve as the public entry point.

It will:

-   Accept HTTPS connections.
-   Serve the frontend.
-   Forward backend API requests to FastAPI.
-   Redirect HTTP to HTTPS.
-   Keep the backend inaccessible from the public internet.

## 13.2 Network architecture

``` text
Internet
   |
   v
Oracle Public IP
   |
   v
Nginx
   |
   +-- Frontend
   |
   +-- /api
         |
         v
      FastAPI
         |
         v
   Restricted Controller
```

FastAPI should listen on localhost, for example:

``` text
127.0.0.1:8000
```

Only Nginx should expose the web application publicly.

A domain name is optional initially but recommended for HTTPS
deployment.

# 14. VM Power Management

The Oracle VM should normally remain running.

The Minecraft server can be independently stopped and started.

  Component          Expected state
  ------------------ -----------------
  Ubuntu VM          Running
  Docker Engine      Running
  Control panel      Running
  Backup scheduler   Enabled
  Minecraft          User-controlled

Minecraft start:

``` bash
sudo docker compose start
```

Minecraft stop:

``` bash
sudo docker compose stop -t 120
```

Stopping Minecraft does not stop the VM.

The world remains stored on the host disk.

Stopping the VM does not automatically delete the boot volume, but
terminating or reclaiming an instance must not be assumed to preserve
it.

# 15. Disaster Recovery Architecture

## 15.1 Failure scenario

Suppose Oracle reclaims the original VM.

The following resources are independent of the original VM:

-   GitHub repository.
-   Oracle Object Storage bucket.
-   Uploaded backup archives.
-   Backup manifests.

The original control panel will no longer be accessible because it was
hosted on the reclaimed VM.

Recovery will initially be performed through Oracle Console and SSH.

## 15.2 Recovery steps

### Step 1 -- Create a new VM

Create a new Oracle VM.

Use:

-   Ubuntu 24.04 ARM64.
-   VM.Standard.A1.Flex.
-   2 OCPUs.
-   12 GB RAM.
-   A suitable boot volume.

Availability of Always Free capacity is not guaranteed.

### Step 2 -- Connect through SSH

``` powershell
ssh -i mohan-server.key ubuntu@NEW_PUBLIC_IP
```

### Step 3 -- Install required packages

Update Ubuntu:

``` bash
sudo apt update
sudo apt upgrade -y
```

Install Docker and supporting utilities.

### Step 4 -- Clone GitHub repository

``` bash
git clone YOUR_PRIVATE_REPOSITORY_URL
```

This restores the configuration and recovery scripts.

### Step 5 -- Configure OCI identity

The replacement VM needs to be included in the appropriate Dynamic
Group.

Update the IAM policy or dynamic-group matching rule if the old VM was
matched using its exact instance OCID.

Verify that the new VM can authenticate to Object Storage.

### Step 6 -- Download backup

The recovery script will:

1.  Read the latest manifest.
2.  Identify the newest successful backup.
3.  Download the archive.
4.  Download the checksum.
5.  Verify SHA-256.
6.  Reject corrupted or incomplete archives.

### Step 7 -- Restore world

Extract the archive into the Minecraft data directory.

Example:

``` bash
tar -xzf minecraft-backup.tar.gz
```

The actual extraction command will be implemented with the correct
destination path and ownership.

### Step 8 -- Start Minecraft

``` bash
sudo docker compose up -d
```

Verify:

``` bash
sudo docker compose ps
```

View logs:

``` bash
sudo docker compose logs -f
```

### Step 9 -- Restore control panel

Install and start the FastAPI application and Nginx.

Reconfigure HTTPS.

### Step 10 -- Update IP and DNS

The new instance may have a different public IP.

Update the domain's DNS record if one is configured.

Inform friends of the new server address if necessary.

## 15.3 Recovery script

The planned recovery interface:

``` bash
./restore.sh --latest
```

This is a planned script interface, not an already-created executable.

It will perform the complete restore procedure with validation and
confirmation.

# 16. GitHub Repository Structure

Create a private repository:

``` text
minecraft-infrastructure
```

Proposed structure:

``` text
minecraft-infrastructure/
|
+-- minecraft/
|   +-- compose.yaml
|   +-- .env.example
|   +-- README.md
|
+-- control-panel/
|   |
|   +-- frontend/
|   |   +-- index.html
|   |   +-- style.css
|   |   +-- app.js
|   |
|   +-- backend/
|       +-- main.py
|       +-- auth.py
|       +-- minecraft_controller.py
|       +-- backup_service.py
|       +-- requirements.txt
|
+-- backup/
|   +-- backup.sh
|   +-- cleanup.sh
|   +-- verify.sh
|
+-- recovery/
|   +-- restore.sh
|   +-- install.sh
|   +-- configure-oci.sh
|
+-- nginx/
|   +-- minecraft-control.conf
|
+-- docs/
    +-- architecture.md
    +-- recovery.md
```

Never commit:

-   SSH private keys.
-   OCI API credentials.
-   Passwords.
-   Session signing secrets.
-   Actual secret environment files.
-   Sensitive backup archives.

# 17. Resource and Storage Management

## 17.1 Initial resource allocation

  Resource                                       Allocation
  ------------------- -------------------------------------
  Total RAM                                           12 GB
  Minecraft                                            4 GB
  Ubuntu and Docker                               Remaining
  Control panel                                 Lightweight
  Backup process        Temporary additional memory and CPU

## 17.2 Storage allocation

  Resource                               Planned allocation
  ---------------- ----------------------------------------
  Boot volume                                        100 GB
  Object Storage     Within available Always Free allowance
  GitHub                                 Configuration only

Monitor actual world size and compressed archive size.

Do not assume seven daily archives will always fit within the free
storage allowance.

## 17.3 Monitoring commands

RAM:

``` bash
free -h
```

CPU:

``` bash
htop
```

Disk:

``` bash
df -h
```

Docker:

``` bash
sudo docker ps
```

Container logs:

``` bash
sudo docker logs minecraft
```

Docker disk usage:

``` bash
sudo docker system df
```

Do not run Docker volume deletion commands as routine cleanup because
they may destroy Minecraft data.

# 18. Backup Failure Handling

The backup system must handle the following situations.

  -----------------------------------------------------------------------
  Failure                             Expected behaviour
  ----------------------------------- -----------------------------------
  Minecraft not running               Back up safely without
                                      unnecessarily starting it

  Object Storage unavailable          Retain existing backups and report
                                      failure

  Archive creation fails              Restart Minecraft if it was running

  Upload fails                        Keep previous successful backups

  Checksum mismatch                   Reject backup and report failure

  Two backup requests                 Reject or queue the second request

  VM reboot during backup             Detect incomplete job and recover
                                      safely

  Insufficient storage                Stop cleanup until a verified
                                      backup exists

  Restore failure                     Preserve pre-restore copy and do
                                      not claim success
  -----------------------------------------------------------------------

Backup scripts must log their actions and exit with appropriate status
codes.

# 19. Important Security Requirements

1.  Never expose Docker's unrestricted API to the internet.
2.  Never store SSH private keys in the website.
3.  Never put OCI credentials in frontend JavaScript.
4.  Use Instance Principals for cloud backup authentication.
5.  Keep the Object Storage bucket private.
6.  Restrict IAM access to the intended bucket.
7.  Use HTTPS for the control panel.
8.  Hash passwords.
9.  Rate-limit login attempts.
10. Require confirmation before deleting or restoring backups.
11. Restrict SSH access to trusted IP addresses where possible.
12. Use a whitelist as an additional Minecraft access restriction.
13. Prefer online-mode authentication or a private VPN for offline mode.
14. Back up important data outside the original VM.
15. Never delete old verified backups before confirming a replacement
    backup is valid.

# 20. Complete Implementation Roadmap

  Phase   Task                                     Status
  ------- ---------------------------------------- -----------
  1       Finalize Vanilla Minecraft settings      Finalized
  2       Finalize 12-chunk view distance          Finalized
  3       Select exact Minecraft version           Pending
  4       Create private GitHub repository         Done
  5       Create Object Storage bucket             Pending
  6       Configure Dynamic Group and IAM          Pending
  7       Create Ubuntu A1 VM                      Pending
  8       Configure SSH and firewall               Pending
  9       Install Docker                           Pending
  10      Deploy Vanilla Minecraft                 Pending
  11      Verify multiplayer access                Pending
  12      Develop FastAPI backend                  Pending
  13      Develop frontend dashboard               Pending
  14      Implement restricted Docker controller   Pending
  15      Configure Nginx and HTTPS                Pending
  16      Implement manual backup                  Pending
  17      Implement automatic backup               Pending
  18      Implement backup history                 Pending
  19      Implement restoration                    Pending
  20      Test disaster recovery                   Pending

# 21. Final Expected Result

At the end of implementation, the infrastructure should provide:

## Minecraft hosting

-   Vanilla Java Edition.
-   Four-player multiplayer.
-   12-chunk view distance.
-   6-chunk simulation distance.
-   Independent start and stop controls.

## Web control panel

-   Password-protected login.
-   Server start, stop and restart.
-   Status and player information.
-   Recent logs.
-   Manual backup.
-   Automatic backup management.
-   Backup history.
-   World restoration.

## Backup infrastructure

-   GitHub configuration repository.
-   Oracle Object Storage world backups.
-   Daily scheduled backups at 3 AM IST.
-   Seven-day retention when storage permits.
-   SHA-256 verification.
-   Failure reporting.

## Disaster recovery

-   Create a replacement VM.
-   Reconfigure Oracle IAM identity.
-   Retrieve the latest verified world archive.
-   Restore the Minecraft world.
-   Restart the server.
-   Redeploy the control panel.

------------------------------------------------------------------------

# 22. Official Technical References

1.  Oracle Always Free Resources:
    https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm

2.  Oracle Object Storage:
    https://docs.oracle.com/en-us/iaas/Content/Object/Concepts/objectstorageoverview.htm

3.  Oracle Object Storage IAM Policies:
    https://docs.oracle.com/en-us/iaas/Content/Identity/Reference/objectstoragepolicyreference.htm

4.  Docker Engine Security: https://docs.docker.com/engine/security/

5.  Docker Minecraft Server Documentation:
    https://itzg.github.io/docker-minecraft-docs/

6.  Minecraft Server Properties:
    https://minecraft.wiki/w/Server.properties

7.  Oracle Instance Principals:
    https://docs.oracle.com/en-us/iaas/Content/Identity/Tasks/callingservicesfrominstances.htm

------------------------------------------------------------------------

**Document status:** Architecture and implementation specification.

**Important:** This document describes the planned system. No VM,
repository, bucket, control panel, backup job or recovery script has
been created yet. All example identifiers, passwords, repository URLs,
IP addresses and credentials must be replaced with actual deployment
values.
