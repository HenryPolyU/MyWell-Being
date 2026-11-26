# Deployment Guide: Server Setup and SSH Tunneling

## 1. Purpose and deployment scope

This guide explains how to deploy a frontend, backend, and database from published container images and access the application through an SSH tunnel. The commands use `v0.2.2` as a deployment example.

The deployment consists of:

- Frontend, accessible on the server at `127.0.0.1:3000`.
- Backend, accessible on the server at `127.0.0.1:8000`.
- Database, accessible on the server at `127.0.0.1:5432`.
- Browser access through an SSH tunnel.
- Remote LLM API for inference.

This is a localhost-only development/test deployment, not a public production deployment.

**A repository clone is not required.** The source code and migrations are already included in the published application images. Only deployment configuration, credentials, and persistent data are stored separately on the server.

The instructions below run on the **remote server through an SSH client**, unless explicitly marked as client-computer/browser steps. Do not execute them on a local development machine by mistake.

## 2. Prerequisites and SSH access

Required resources:

- An IT-authorized server account with `sudo` access.
- Access through the permitted university wired network or Staff VPN.
- An SSH client on the client computer.
- Permission to read the private application images in the container registry.
- An LLM API key.

Use the SSH port assigned by the server administrator. The following ports are the values provided for this deployment:

| Connection | Port |
|---|---|
| SSH | `10022` |
| RDP | `13389` |

SSH is sufficient for container deployment. RDP is not required.

In the SSH client, enter the assigned server IP, select SSH, and set port `10022`. On first connection, verify the SSH host-key fingerprint with IT through a trusted channel before accepting it. A subsequent unexpected host-key change also requires verification.

After signing in:

```bash
cat /etc/os-release
sudo -v
df -h /
```

Use the output of `/etc/os-release` from the target server to identify its distribution and version before choosing installation commands. Password entry for `sudo` does not display characters.

Check available disk space and use storage approved for the target server.

## 3. Install the container runtime and orchestration plugin

Skip this section if the container runtime and orchestration plugin are already installed:

```bash
sudo docker --version
sudo docker compose version
```

The installation commands below target the distribution identified by `ID=ubuntu`, `VERSION_ID=24.04`, and codename `noble` in `/etc/os-release`. Confirm those values before proceeding. For a different environment, follow the runtime's official installation instructions for that system.

For that confirmed environment, add the runtime's official package repository:

```bash
sudo apt update
sudo apt install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
```

Paste the following block, including the final `EOF`:

```bash
sudo tee /etc/apt/sources.list.d/docker.sources > /dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: noble
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
```

Install and start the runtime:

```bash
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io \
  docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo docker run --rm hello-world
```

A successful test-container greeting confirms that the runtime can download and run a container.

If conflicting container-runtime packages are already installed, consult the [official installation instructions](https://docs.docker.com/engine/install/ubuntu/) before replacing them. Do not uninstall shared services without authorization.

This guide uses `sudo docker`. An error accessing `/var/run/docker.sock` without `sudo` indicates a permissions issue, not that images or containers have disappeared. Runtime-management group membership grants effectively root-level access and should not be added casually on a shared server.

## 4. Authenticate to the container registry

The example image addresses are:

Replace `<GITHUB_ID>` with the registry owner's ID in lowercase before running the commands or saving the configuration.

```text
ghcr.io/<GITHUB_ID>/mywellbeing-frontend:v0.2.2
ghcr.io/<GITHUB_ID>/mywellbeing-backend:v0.2.2
```

For private images, use credentials supported by the registry and grant only the access required to download images. For the registry used in the commands below, create a **personal access token (classic)** with:

- `read:packages` scope.
- An appropriate expiration date.
- An account authorized to read the packages.
- Any organization-required SSO authorization.

A fine-grained token used to clone a repository is not a substitute for this registry's authentication. Do not grant package write/delete permissions merely to download images.

On the server:

```bash
sudo docker login ghcr.io -u <GITHUB_ID>
```

Paste the classic token at the password prompt. Do not use your hosting-platform account password, embed a token in a command/URL, or share it in chat.

Expected result:

```text
Login Succeeded
```

Download the images, stopping if any command fails:

```bash
sudo docker pull ghcr.io/<GITHUB_ID>/mywellbeing-backend:v0.2.2
sudo docker pull ghcr.io/<GITHUB_ID>/mywellbeing-frontend:v0.2.2
sudo docker pull postgres:16-alpine
```

With `sudo`, registry credentials are normally saved in root's container-client configuration. Without a credential helper, they are not encrypted. Retain them only in accordance with IT policy. To remove the saved login after downloading:

```bash
sudo docker logout ghcr.io
```

Logging out does not delete downloaded images or stop containers.

## 5. Prepare a private deployment directory

```bash
mkdir -p ~/deployments/mywellbeing
chmod 700 ~/deployments/mywellbeing
cd ~/deployments/mywellbeing
mkdir -p results
```

Expected layout after setup:

```text
~/deployments/mywellbeing/
  .env
  compose.yaml
  results/
```

Directory mode `700` limits access to the account owner, but root and privileged administrators can still access it. Users sharing one server login are not isolated from one another.

### Create the environment file

If the earlier environment backup exists:

```bash
ls -l ~/.mywellbeing-env-backup
cp --update=none ~/.mywellbeing-env-backup .env
```

If no backup exists, create a new file:

```bash
touch .env
```

In either case:

```bash
chmod 600 .env
nano .env
```

Configure one entry per line, replacing the placeholders:

```dotenv
DB_NAME=mywellbeing
DB_USER=mywellbeing
DB_PASSWORD=REPLACE_WITH_A_LONG_RANDOM_ALPHANUMERIC_PASSWORD
NVIDIA_API_KEY=REPLACE_WITH_A_VALID_NVIDIA_NIM_KEY
NVIDIA_NIM_BASE_URL=https://integrate.api.nvidia.com/v1
TAVILY_API_KEY=
APP_ENV=development
DEV_TEST_USER_EMAIL=tester@example.edu
CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
```

Important distinctions:

- `DB_PASSWORD` is the database password, not the SSH or website password. Use a unique random value, preferably at least 32 alphanumeric characters.
- `NVIDIA_API_KEY` is the LLM API credential, not a registry token. Startup health does not prove every model/API request will succeed.
- `TAVILY_API_KEY` is optional for web search; leave it empty if unused.
- `DEV_TEST_USER_EMAIL` identifies the test login. Its password is set separately.
- `APP_ENV=development` supports this HTTP tunnel test. Production requires appropriate HTTPS and production configuration.

In the terminal editor opened above:

1. Move with the arrow keys and edit only the intended value.
2. Paste using the SSH client's configured paste action, commonly right-click or Shift+Insert.
3. Press **Ctrl+O**, then **Enter** to save.
4. Press **Ctrl+X** to exit.

Check permissions without displaying secrets:

```bash
ls -l .env
```

Expected permissions: `-rw-------`.

Never commit `.env`, paste it into chat, or share screenshots containing keys. Editor selections can also be included in chat attachments. Revoke and replace any exposed credentials.

## 6. Create the image-only deployment configuration

The repository's development configuration is not required. Use this standalone configuration in the deployment directory.

On a first-time setup, create `compose.yaml` with the following block. If the file already exists, inspect/edit it instead of overwriting it blindly.

```bash
cat > compose.yaml <<'EOF'
name: tdg-local

services:
  database:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: ${DB_NAME:-mywellbeing}
      POSTGRES_USER: ${DB_USER:-mywellbeing}
      POSTGRES_PASSWORD: ${DB_PASSWORD:?Set DB_PASSWORD}
    ports:
      - "127.0.0.1:5432:5432"
    volumes:
      - postgres-data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $$POSTGRES_USER -d $$POSTGRES_DB"]
      interval: 5s
      timeout: 5s
      retries: 10

  backend:
    image: ghcr.io/<GITHUB_ID>/mywellbeing-backend:v0.2.2
    env_file:
      - .env
    environment:
      DB_HOST: database
      DB_PORT: "5432"
    ports:
      - "127.0.0.1:8000:8000"
    volumes:
      - ./results:/app/results
    depends_on:
      database:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health')"]
      interval: 15s
      timeout: 5s
      start_period: 60s
      retries: 10

  frontend:
    image: ghcr.io/<GITHUB_ID>/mywellbeing-frontend:v0.2.2
    environment:
      BACKEND_API_URL: http://backend:8000
    ports:
      - "127.0.0.1:3000:3000"
    depends_on:
      backend:
        condition: service_healthy

volumes:
  postgres-data:
EOF
```

Containers communicate over the deployment network using service names. Inside the backend, `database:5432` reaches the database. Inside the frontend, `backend:8000` reaches the API. Container `localhost` would refer to that container itself, not another service.

The browser uses the frontend's same-origin `/api` proxy, so only frontend port `3000` needs SSH forwarding.

Persistent storage:

- Database: deployment-managed `tdg-local_postgres-data` volume.
- Reports' uploaded media/results: server directory `./results`.
- Credentials/configuration: `.env`, separate from images and database storage.

Do not change the deployment project name or directory casually: doing so can select a different database volume or results directory.

## 7. Initialize and start the services

Run each command individually. Stop and investigate if any command fails.

### Check for conflicts

```bash
sudo docker ps -a --format "table {{.Names}}\t{{.Status}}\t{{.Ports}}"
sudo ss -ltnp '( sport = :3000 or sport = :8000 or sport = :5432 )'
```

Do not stop another user's containers. If your earlier standalone `tdg-frontend-test` container is running, stop that specific container before starting the new frontend:

```bash
sudo docker stop tdg-frontend-test
```

Skip this command if that container does not exist.

### Validate and pull

```bash
sudo docker compose config --quiet
sudo docker compose pull
```

Successful configuration validation produces no output. Avoid sharing plain `docker compose config` output because it can contain expanded credentials.

### Start the database and apply migrations

```bash
sudo docker compose up -d database
sudo docker compose ps
```

Wait for the database to report `healthy`, then initialize/update its schema:

```bash
sudo docker compose run --rm --no-deps backend alembic upgrade head
```

Do not start the application against an incompletely migrated database.

### Start backend and frontend

```bash
sudo docker compose up -d backend frontend
sudo docker compose ps
curl --max-time 10 http://127.0.0.1:8000/health
curl -I --max-time 10 http://127.0.0.1:3000/login
```

Expected observations:

- Database and backend report `healthy`.
- Frontend reports `Up`.
- Backend health returns JSON containing `"status":"ok"`.
- `/login` returns HTTP `200`.
- Frontend root `/` may return HTTP `307` redirecting to `/login`; that is normal.
- Host port mappings begin with `127.0.0.1`, not `0.0.0.0` or the server network IP.

The tested deployment returned:

```json
{"status":"ok","activeConversationSessions":0}
```

The session count and response fields may differ in other releases.

## 8. Create the test login

For the tested `v0.2.2` development image:

```bash
sudo docker compose exec backend python -m app.seed_test_user
sudo docker compose exec backend python -m app.set_test_user_password
```

The first command creates the configured development user if absent. The second prompts for a new website password and confirmation. Input is hidden.

These utilities require `APP_ENV=development` and `DEV_TEST_USER_EMAIL`. They are not production account-provisioning procedures. Newer releases may introduce different administration utilities; consult the documentation for the deployed release rather than assuming commands remain unchanged.

## 9. Open the application through an SSH tunnel

On the **client computer**, keep the SSH client connected and open its local port-forwarding settings.

Set:

| Setting | Value |
|---|---|
| Source port | `3000` |
| Destination | `127.0.0.1:3000` |
| Tunnel type | Local |

Save and activate the forwarding rule. Some clients require reconnecting to activate it. Do not enable access to local forwarded ports from other hosts.

Open this URL in the client browser:

```text
http://localhost:3000/login
```

Sign in using `DEV_TEST_USER_EMAIL` and the password set in the previous section.

Only port `3000` is forwarded. The database and backend do not need direct browser exposure.

### Avoid opening a local development instance by mistake

If a frontend already uses port `3000` on the client computer, the tunnel may fail and the browser may reach that local application instead.

Use source port `13000`, keeping destination `127.0.0.1:3000`, then open:

```text
http://localhost:13000/login
```

If CORS rejects a feature on this alternate origin, add `http://localhost:13000` to `CORS_ORIGINS` in the server `.env` and recreate the backend:

```bash
sudo docker compose up -d backend
```

The SSH client's event log can show tunnel/listener failures. If an existing tunnel failed because of a port conflict, reconnect after resolving the conflict.

## 10. Daily start, stop, and diagnostics

Always run deployment commands from the deployment directory:

```bash
cd ~/deployments/mywellbeing
```

Start:

```bash
sudo docker compose up -d
sudo docker compose ps
```

Stop this project's services without deleting data:

```bash
sudo docker compose stop
```

Inspect logs:

```bash
sudo docker compose logs --tail 50 backend frontend
sudo docker compose logs --tail 50 database
```

Review logs for sensitive content before sharing them.

Exit SSH:

```bash
exit
```

Closing the SSH client closes the tunnel but does not stop detached containers. This configuration has no automatic restart policy; after a server reboot, verify the container runtime is running and start the project again.

**Do not use `docker compose down -v`: it deletes the database volume.** Do not stop the entire container daemon or prune shared resources merely to stop this project.

## 11. Update to a newly published image

The repository's image-publishing workflow builds and pushes release images when a valid `vX.Y.Z` tag is pushed. It does not automatically deploy them to the server.

For an update:

1. Confirm the new release images were successfully published and review release-specific migration/configuration changes.
2. Back up the database, `results`, and configuration using an approved procedure. Merely copying `.env` is not a database or media backup.
3. Edit the frontend/backend image tags in `compose.yaml`, preferably using matching release versions.
4. Download before stopping the current services:

   ```bash
   sudo docker compose config --quiet
   sudo docker compose pull
   ```

5. Stop the application services, leaving the database running:

   ```bash
   sudo docker compose stop frontend backend
   sudo docker compose run --rm --no-deps backend alembic upgrade head
   ```

6. If migrations succeed, recreate services with the selected images:

   ```bash
   sudo docker compose up -d backend frontend
   sudo docker compose ps
   curl --max-time 10 http://127.0.0.1:8000/health
   ```

7. Verify a real sign-in and relevant application features through the SSH tunnel.

`docker pull` alone does not update existing containers. `docker start` also reuses their old image/configuration. The command `docker compose up -d` recreates containers when the configured image or environment changes.

Changing `DB_PASSWORD` in `.env` does not change the password inside an already initialized database volume; database password rotation requires a coordinated database/configuration update.

Do not assume reverting image tags safely rolls back a database migration. Preserve backups and assess schema compatibility first.

Automatic deployment can be added later. For a server subject to university network restrictions, confirm an IT-approved connectivity/runner design. Do not expose SSH or the container-management API publicly merely to enable CI/CD.

## 12. Troubleshooting

| Symptom | Meaning / next action |
|---|---|
| Permission denied on `/var/run/docker.sock` | Use `sudo docker`; inspect images and containers before assuming they were deleted. |
| Registry `unauthorized` | Log in using an authorized classic PAT with `read:packages`. Check expiry/package access. |
| Image tag not found | Confirm that the requested version was actually published. A successful test workflow alone is not publication. |
| Port already allocated | Check `docker ps` and `ss`; resolve only your own service conflicts or select approved alternative ports. |
| Backend unhealthy | Inspect backend logs and database health. Check migrations, credentials, network access, and provider configuration. |
| API authentication fails | Replace invalid/revoked keys and recreate the backend; container startup alone is not proof of API-key validity. |
| Website opens but is the wrong instance | Check client port conflicts; use a distinct local SSH source port. |
| HTTP `307` at `/` | Expected redirect to `/login`. |
| Remote IP port `3000` fails but the server HTTP check succeeds | The application works locally; routing, firewall, infrastructure network rules, or localhost binding may prevent remote access. |

Container images are managed by the server's runtime, not by a cloned project directory:

```bash
sudo docker image ls
sudo docker ps -a
sudo docker info --format '{{.DockerRootDir}}'
```

Do not manually delete files in runtime storage directories. Container resources are shared across users with access to the same daemon.

## 13. Direct-IP access and public deployment

The tested final setup intentionally does **not** support:

```text
http://SERVER_IP:3000/login
```

All host ports are bound to `127.0.0.1`. Direct-IP access would require an approved network-interface binding and permitted network/firewall rules.

If an HTTP check succeeds on the server but a client TCP connection fails, inspect the binding, routing, and permitted network rules. Do not disable firewalls or broaden exposure as a workaround.

The supplied university technical notes require coordination with the university IT team before internet-facing launch:

1. Obtain approval for an internet-facing application using the school's IP.
2. Perform system vulnerability scanning and remediate the required Critical, Severe, and Moderate findings.
3. Perform web vulnerability scanning and remediate the required Critical, High, and Medium findings.
4. Install/confirm the required log-collection agent and host-security software, and provide web-log collection paths.
5. Complete university DNS registration and place the application under WAF protection after the prerequisite steps.

Confirm current requirements with the university IT team. Coordinate HTTPS certificates, permitted traffic sources, reverse proxy/WAF configuration, and container log collection. Do not assume container stdout logs automatically satisfy the web-log collection requirement.

Before real-user or production use, also establish appropriate consent, access control, backup, retention/deletion, encryption, and incident-response procedures for sensitive wellbeing records.

## 14. Optional cleanup of an unnecessary clone

A repository clone is not needed for image-only deployment.

For future cleanup, first inspect the exact directory and account for ignored files such as `.env`. `git status --short` does not show ignored credentials. Verify any required backup before deleting a narrowly identified clone directory.

Deleting a clone does not remove container images or containers. Do not delete `~/deployments/mywellbeing`, its `.env`, `results`, or the database volume as part of source-code cleanup.
