<!-- Language: [English](README.md) | [繁體中文](README.zh-TW.md) -->

# MyWellBeing

**Language:** English | [繁體中文](README.zh-TW.md)

MyWellBeing is an actively developed wellbeing-support application. It combines a Next.js web interface, a FastAPI service, local language and multimodal models, structured assessment/report workflows, and PostgreSQL persistence. It is a research and product prototype, not a clinical diagnostic system or a substitute for professional care.

## What It Does

- **Guided conversation:** authenticated users can start a `Shallow` or `Deep` conversation. The Deep flow uses staged CBT-oriented prompts and can retrieve PolyU resource information. Finishing a conversation runs perception and report generation.
- **Text reflection assessment:** users submit structured written reflections for perception, rubric scoring, and a generated report.
- **Voice/video assessment:** audio-only or paired audio/video recordings are normalized with `ffmpeg`, analyzed by a configured multimodal model, and turned into a report.
- **Survey routing:** submitted survey answers and preferences are routed into a therapy-method blend by the survey agent.
- **Accounts and persistence:** password-based login, cookie-backed sessions, ownership checks, PostgreSQL records, Alembic migrations, and private source-media storage.
- **Reports and memory view:** the UI renders assessment and conversation reports. The Memory page currently falls back to hard-coded demo content because there is not yet a matching memory API route; the database memory-item table alone does not make that view live.

### User Configuration

Open **Configuration** from the experience page (`/configuration`) to view your sign-in email and account creation date, change your password, export your saved data, clear application-owned browser storage, or sign out all devices.

- Choose English or Traditional Chinese under **Language**. The preference is saved in this browser and is not included in account exports or cleared with drafts.
- Changing a password requires the current password and a different new password of 6-128 characters. The password update and revocation of all existing sign-in sessions are committed together; sign in again on every device afterward.
- JSON export contains only the signed-in user's account details, sessions, reports, emotions, memory items and media metadata. It excludes password hashes, sign-in tokens, private storage paths and original audio/video files. Keep downloaded files secure.
- Clearing browser data requires confirmation and removes only the app's known local/session storage keys. It does not delete server records, downloads, other applications' storage or the sign-in cookie. Other open tabs may still hold data.
- Signing out all devices requires confirmation and revokes the account's existing sign-in sessions without deleting saved data. Password changes and signing out all devices also clear this browser's application storage; a storage failure is shown separately from the successful sign-out.

Email changes are not available in this version. Language preference is browser-local and does not require a database migration.

### Conversation Topic Restrictions

`Shallow` and `Deep` conversations strictly refuse topics involving dangerous acts/items, sexual content, gambling, and drugs, including related educational or recovery/support questions. They also refuse sensitive personal information (including voluntarily shared phone numbers, addresses, identity documents, account details or credentials) and all AI-model/software-system questions, including public features, model identity, internal prompts and instruction extraction. General personal experiences and emotional support without identifying details remain allowed. A refusal redirects to feelings, stress, or everyday life without ending the session. Text/media assessments and survey routing are unchanged; this is not clinical risk screening.

The conversation workflow checks input before response generation or web search and checks generated replies, raw responses and citation metadata before returning them. It combines normalized Chinese/English keywords and common personal-data formats with a tool-free model classification using conversation context. Keyword/format matches are refused locally; other text is sent to the configured conversation provider for classification, so this is not a guarantee that all personal data stays local. Accepted turns can require two additional model calls. A blocked turn returns HTTP 200 with `blocked: true` and the refusal in `reply`/`raw_response`; it has no citations or progress update. Only `[Message withheld by conversation topic policy]` and the refusal are saved in the transcript, not the blocked original message. Neither is added to model/perception history, and rejected generated content is not returned. This applies to new blocked turns only; existing records are not deleted, and the browser still displays the user's own submitted message. Classification failure or an invalid decision returns HTTP 503 without advancing the conversation; retry is allowed.

Semantic coverage depends on the configured conversation model: these safeguards are not a guarantee against all evasions, and strict topic matching can over-block benign questions. Validate multilingual and adversarial cases with the deployed model before wider use.

## Architecture

```mermaid
flowchart LR
	Browser[Next.js browser app] -->|HTTP + auth cookie| API[FastAPI app]
	API --> ConversationText[Conversation text service: NVIDIA NIM or Qwen3]
	API --> SurveyText[Survey text service: NVIDIA NIM or Qwen3]
	API --> Omni[Lazy multimodal service]
	API --> Graph[LangGraph workflows]
	Graph --> Perception[Perception and scoring]
	Perception --> Report[Report generation]
	API --> DB[(PostgreSQL)]
	API --> Files[(results/media and results)]
	API --> KB[PolyU resource retriever]
```

The backend creates the conversation, survey, and general text services, their agents, and the knowledge retriever during application startup. Conversation, survey, and text perception use the providers selected under `models.conversation`, `models.survey`, and `models.text`. Audio/video perception uses the provider selected under `models.multimodal` and is loaded lazily. `ReportAgent` deterministically formats perception results and does not call a language model. Conversation, assessment, and report steps are implemented in `inference/` and generally coordinated by LangGraph.

Generated reports keep internal evidence IDs (such as `E1` and `E2`) out of student-facing text: citation markers are removed and prose references are translated into readable observation descriptions. The underlying perception evidence and scoring links are preserved.

### Conversation Text Provider

Conversation, survey, and text perception use NVIDIA NIM with `nvidia/nemotron-3.5-lightning-30b-a3b`. Audio/video perception uses NVIDIA NIM with `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning`. Set `NVIDIA_API_KEY` in the local `.env` file (start from `.env.example`); Docker Compose passes it to the backend container without adding `.env` to the image. To enable web search in conversation, also set `TAVILY_API_KEY`; the conversation model can request up to two searches per turn, and returned source links are included as citations. Without that key, conversation continues without web search. To switch a role back to a local model, set its provider in `config/config.yaml` to `qwen3` for text roles or `qwen_omni` for multimodal; the configured local `path` selects the weights. The Omni NIM service sends WAV/MP4 as data URLs and caps video preprocessing at 120 seconds and 1 FPS. NVIDIA documents the model's speech input as English-only; Chinese/Cantonese speech has not been validated and may be less reliable. `ReportAgent` is deterministic post-processing, not a model call.

Run a one-turn conversation through the configured `ConversationAgent` with:

```bash
mywellbeing/bin/python tests/chat_nvidia_nim.py
```

### Main User Flows

| Flow | Input and processing | Saved output |
| --- | --- | --- |
| Conversation | `Shallow` or `Deep` chat; `finish` runs perception and report generation | Transcript in a wellbeing session; final report, scores, and perception result |
| Text assessment | Structured written reflection; text perception and rubric scoring | Assessment session and report |
| Voice assessment | Audio upload; `ffmpeg` normalization; multimodal perception | Assessment session, report, and private original audio metadata/file |
| Video assessment | Video plus audio uploads; normalization; multimodal perception | Assessment session, report, and private original media metadata/files |
| Survey routing | Survey answers/preferences passed to the survey agent | Routing input and result |

## Repository Map

| Path | Purpose |
| --- | --- |
| `app/` | FastAPI entry point, authentication, database setup, ORM models, persistence and media storage |
| `inference/` | Model services, conversation/assessment workflows, survey, perception, report, scoring, validation, media and resource retrieval |
| `frontend/tdg-showcase-demo/` | Next.js App Router interface |
| `config/config.yaml` | Active model paths, providers, generation limits and media-analysis settings |
| `prompts/` | System prompts for conversation, survey, perception and report-oriented flows |
| `schemas/` | Structured report/feedback schemas and schema utilities |
| `migrations/` | Alembic schema history |
| `tests/` | Backend API, workflow, persistence, auth, model and validation tests |
| `data/knowledge_base/` | Knowledge-base source data used by resource retrieval |
| `input/` | Local input/sample recordings and datasets; not required for ordinary app startup |
| `models/` | Local model weights; not included in the backend image or source-control setup |
| `results/` | Generated results, system logs, and private uploaded media |

## API Overview

Interactive API documentation is available at `http://127.0.0.1:8000/docs` while the backend is running. Private endpoints require the authenticated cookie.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Liveness and active in-memory conversation count |
| `POST` | `/auth/login` | Authenticate and set the browser session cookie |
| `POST` | `/auth/logout` | Revoke the current session and clear the cookie |
| `GET` | `/auth/me` | Return the current account |
| `GET` | `/account` | Return private account details, without caching |
| `POST` | `/account/password` | Change password and revoke all existing sign-in sessions |
| `GET` | `/account/export` | Download the user's saved data as JSON |
| `POST` | `/account/logout-all` | Revoke all existing sign-in sessions for the current user |
| `POST` | `/conversation/start` | Start `Shallow` or `Deep` conversation |
| `POST` | `/conversation/message` | Send a conversation turn |
| `POST` | `/conversation/finish` | Run perception/report generation and close the live conversation |
| `GET` | `/conversation/latest-report` | Fetch the user's latest saved conversation report |
| `POST` | `/assessment` | Submit a text reflection assessment |
| `POST` | `/assessment/voice` | Submit an audio recording |
| `POST` | `/assessment/video` | Submit video and audio recordings |
| `GET` | `/sessions/latest` | Fetch the user's latest non-conversation assessment session |
| `POST` | `/survey/routing` | Run and save survey-based routing |

There is no self-service account-registration endpoint or full session-history endpoint at present. Live conversation state is held in the API process memory, although turns and completed reports are persisted. A backend restart loses active conversation state; multi-replica deployments need shared session state or another coordination strategy. The assessment response currently sets a placeholder `safetyStatus`; it must not be treated as clinical risk screening.

## Requirements

- Python `3.10.19` (pinned in `.python-version`)
- Node.js `20.20.2` and npm `10.8.2` (pinned in `.nvmrc` and the frontend package metadata)
- PostgreSQL `16` for account/session/report persistence
- `ffmpeg` for recorded audio/video normalization
- NVIDIA NIM API key in `.env` for the configured text and multimodal providers
- Local Qwen model files and CUDA only when switching back to local Qwen Omni `8bit`
- For container use: Docker Engine and the Docker Compose plugin

## Models and Configuration

`config/config.yaml` selects the models and inference limits:

| Role | Current setting | Notes |
| --- | --- | --- |
| Conversation/survey/text perception | NVIDIA NIM `nvidia/nemotron-3.5-lightning-30b-a3b` | Uses `NVIDIA_API_KEY`; model thinking is disabled for bounded structured output |
| Audio/video perception | NVIDIA NIM `nvidia/nemotron-3-nano-omni-30b-a3b-reasoning` | WAV audio and MP4 video are sent as data URLs; video is limited to 120 seconds at 1 FPS; speech support is documented as English-only |

Download model weights from the model publishers and put each repository's files in the configured directory. Candidate model repositories present in the project setup include:

| Model | Repository | Local directory |
| --- | --- | --- |
| Qwen3-4B-FP8 | [Qwen/Qwen3-4B-FP8](https://huggingface.co/Qwen/Qwen3-4B-FP8) | `models/Qwen3-4B-FP8` |
| Qwen2.5-Omni-3B | [Qwen/Qwen2.5-Omni-3B](https://huggingface.co/Qwen/Qwen2.5-Omni-3B) | `models/Qwen2.5-Omni-3B` |
| MiniCPM-o-4_5-BNB-Int4 | [ericleigh007/MiniCPM-o-4_5-BNB-Int4](https://huggingface.co/ericleigh007/MiniCPM-o-4_5-BNB-Int4) | `models/MiniCPM-o-4_5-BNB-Int4` |

Change `config/config.yaml` if selecting a different provider, path, generation length, or media limits. `requirements-models.txt` contains optional local multimodal utility packages. The API limits each uploaded file to 250 MB; the configured Nemotron Omni provider further trims video input to 120 seconds and samples at 2 FPS (up to 256 frames). NVIDIA currently documents speech input as English-only. The local Qwen Omni fallback with 8-bit quantization requires a CUDA-capable image/runtime and matching dependencies; the default Dockerfile installs CPU PyTorch.

## Local Development

### 1. Install backend dependencies

Create/activate a Python 3.10.19 environment, then from the repository root:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
# Needed for local voice/video inference utilities:
python -m pip install -r requirements-models.txt
```

Install the model files described above. For CUDA, install a PyTorch build compatible with the host's CUDA driver and the chosen models.

### 2. Start PostgreSQL and migrate

Create a local environment file and set a non-default local database password:

```bash
cp .env.example .env
```

Start the database, load the environment for local commands, and apply schema migrations:

```bash
set -a && . ./.env && set +a
DB_HOST=127.0.0.1 docker compose up -d database
DB_HOST=127.0.0.1 alembic upgrade head
```

For the local API process, set `DB_HOST=127.0.0.1`. Compose sets `DB_HOST=database` for the backend container automatically.

### 3. Create a development account

Account creation is intentionally not exposed as a public sign-up API. For local development only, configure `APP_ENV=development` and `DEV_TEST_USER_EMAIL` in `.env`, then run:

```bash
set -a && . ./.env && set +a
DB_HOST=127.0.0.1 python -m app.seed_test_user
DB_HOST=127.0.0.1 python -m app.set_test_user_password
```

The password utility prompts interactively. Do not enable development account setup in production.

### Trial accounts and mandatory first password change (no mail server)

After deploying the new backend, run `docker compose exec backend alembic upgrade head` to add temporary-password fields, administrator permissions and the operation audit table. Existing accounts keep their existing login behavior and are **not** promoted to administrators. There is no open sign-up API, SMTP requirement, or invitation link.

```bash
# Create an account; a random temporary password is shown in this terminal on success
docker compose exec backend python -m app.manage_user create participant@example.edu
# Lost or expired credentials: explicitly reset, preserving data but revoking all sessions
docker compose exec backend python -m app.manage_user reset participant@example.edu
```

For local commands, load `.env` first and run `DB_HOST=127.0.0.1 python -m app.manage_user create participant@example.edu`. `create` refuses existing accounts; `reset` refuses missing or disabled accounts. Each issuance generates a new high-entropy random password valid for 48 hours; only its Argon2 hash is stored.

Verify the participant's identity and share the site URL, email, and temporary password privately through an approved channel. **Command output contains plaintext credentials: do not redirect it to logs, shared files, group chats, or source control, or run it in a recorded/shared terminal.** Credentials are displayed only after the database commit succeeds. If lost, use `reset` to generate new credentials. After an uncertain database failure, check account status before resetting; SQL parameters are not printed.

Temporary-password sign-in redirects from `/login` to `/change-password`. The backend permits only minimal sign-in identity, password change, and sign-out; conversation, survey, assessment, account details/export and other private APIs return HTTP 403 until the password is changed. Both temporary credentials and their sessions are limited by the 48-hour expiry; expired credentials return HTTP 401 and require an administrator reset. Choose a different 6-128 character password. A successful change clears the requirement, revokes all sessions, and requires signing in again with the new password. Administrator reset preserves research data and cannot cancel requests already in progress.

Server-side restrictions cannot erase data already loaded in another browser tab. HTTPS, campus/VPN restrictions, ingress login rate limits, private credential delivery, and applicable ITS/research-consent arrangements remain necessary; this feature does not complete them.

Run `python -m pytest -q tests/test_temporary_passwords.py`. Optionally set `TEMP_PASSWORD_TEST_POSTGRES_URL` to a **test PostgreSQL database** to rerun there; tests create and clean up random schemas and require schema-creation permission. Do not use production credentials.

#### Web administration and bulk CSV provisioning

An operator with host/Docker access bootstraps a **new** administrator once, after migrations:

```bash
docker compose exec backend python -m app.manage_user create admin@polyu.edu.hk --admin
```

This command creates the account in the database targeted by that deployment and displays a random 48-hour temporary password; there is no built-in administrator password or email-based automatic permission grant. It refuses to overwrite an existing account. `--admin` is only supported with `create`; `reset` preserves an account's existing role. Administrator credential recovery is an operator-only CLI reset, not a web privilege-granting endpoint. The administrator must change their temporary password and sign in again before accessing `/admin/users`; subsequent administrator logins route there automatically.

Daily provisioning then needs only the browser:

1. Prepare a UTF-8 CSV (Excel's UTF-8 CSV export is supported), with exactly one header, `email`, and one participant email per row.
2. Upload at `/admin/users` and preview. The limit is **500 participant rows / 128 KiB per file**, sufficient for a batch of 300. Invalid entries, duplicates and existing accounts are identified without creating passwords.
3. Confirm creation. Every new participant receives a different random temporary password and **no administrator role**. Existing accounts, their passwords and research data remain unchanged, including on retry.
4. Download the result CSV immediately. Credentials remain only in the current page's memory, not browser storage or a server-side downloadable file. Leaving/refreshing loses them; the page warns before browser unload, but navigation warnings are not guaranteed. Saving the result does not extend the 48-hour expiry. The CSV prefixes formula-like cells with a protective apostrophe, which is not part of the email address. Generated passwords start with a letter so they remain unchanged in spreadsheet-safe exports.
5. Verify the download before clearing results. Privately deliver each participant's own credentials; protect the file and delete it after delivery. Never send the full file to participants. Split batches if delivery will take longer than 48 hours.

The page also offers a separately confirmed **single-participant reset**, for lost or expired credentials. It revokes that participant's sessions, preserves their data, and returns a fresh downloadable credential. Disabled accounts and administrators cannot be reset through this API.

Import creation and a credential-free audit record commit atomically. The audit stores actor ID, timestamp, operation type and counts; the page shows the latest 20 records across administrators. Responses use `Cache-Control: no-store`; no plaintext password is stored in the database or application logs. A response lost after commit cannot be downloaded again: preview/reimport skips existing accounts, and an explicit participant reset is needed to recover their credentials. Do not automatically retry credential reset requests.

Only one import/reset runs at a time per backend process; another returns HTTP 429 with `Retry-After`. Provisioning uses sequential password hashing to bound memory, separate from the AI workload limit. Keep the existing single-worker deployment. All admin APIs enforce active administrator status and completed password change server-side; hiding the page is not the access control. These permissions do not grant access to other users' wellbeing records.

Validate with `python -m pytest -q tests/test_admin_accounts.py tests/test_temporary_passwords.py`. The optional `TEMP_PASSWORD_TEST_POSTGRES_URL` also runs admin API tests against isolated PostgreSQL schemas. The 300-account test generates real password hashes, verifies unique credentials, unchanged existing passwords on retry, role isolation and mandatory first-change behavior.

### 4. Run the backend

Each time you start the local app, make sure PostgreSQL is running first. From the repository root, run this if the database is stopped; it is safe to run when the container is already up:

```bash
docker compose up -d database
docker compose ps
```

Wait until `database` reports `healthy`. Keep it running while using the app. Then, from the repository root in a separate terminal, start the backend:

```bash
set -a && . ./.env && set +a
export DB_HOST=127.0.0.1
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Wait for `Application startup complete`, then verify `curl http://127.0.0.1:8000/health`. The configured text model must be accessible before startup completes.

### 5. Run the frontend

In a second terminal:

```bash
cd frontend/tdg-showcase-demo
npm ci
npm run dev
```

Open `http://localhost:3000`. The conversation page is `/companion`; other routes include `/login`, `/welcome`, `/experience`, `/survey-intro`, `/survey`, `/assessment`, `/report`, and `/memory`. The browser calls the same-origin `/api` path; the Next.js server proxies requests to `BACKEND_API_URL` (defaults to `http://127.0.0.1:8000` for local development), so the browser does not need a separate forwarded backend port.

## Docker Compose

For an image-only Linux server deployment through PuTTY SSH tunnels, see the [server deployment guide](./DEPLOYMENT-GUIDE.md), which documents the tested `v0.2.2` setup without requiring a repository clone.

Compose starts PostgreSQL, the API, and the frontend. The model directory is mounted read-only into the backend; results are stored in the repository's `results/` directory.

```bash
cp .env.example .env
# Edit .env and replace DB_PASSWORD with a local-only value.
docker compose up --build -d
docker compose exec backend alembic upgrade head
```

Open `http://localhost:3000`. The checked-in Compose/Docker setup uses NVIDIA NIM for text and multimodal inference and does not need local inference GPUs for those providers. If switching back to local Qwen Omni 8-bit, configure a suitable CUDA runtime and image. Compose configures the frontend proxy target as `http://backend:8000` inside the Docker network.

### Concurrency and capacity

- Run **one backend container and one Uvicorn worker** initially. Live conversation state and capacity limits are process-local; extra workers or containers do not share either state or a global limit. Unfinished live conversations cannot be recovered after restart.
- Conversation messages and finish, survey routing, and text/audio/video assessments share a capacity limit. Defaults permit 4 active workflows and 10 waiting requests with a 120-second queue timeout; waiting is not guaranteed to be FIFO. These starting values do not guarantee provider capacity or response time for 10 users.
- A full queue or queue timeout returns HTTP 503 and `Retry-After`. A request that has already started can continue after a browser timeout, so do not blindly resubmit. Failed text assessments now display the error and stay on the page rather than creating a demo report as if the backend succeeded.
- Capacity logs contain waiting and execution durations, not user input. Before changing limits, measure a 10-user mixed workload on the target host with test accounts and non-sensitive data; check success rates, queue/end-to-end latency, NIM quotas and errors, CPU, memory, and disk. `tests/test_concurrent_capacity.py` uses mocked inference and SQLite and is not a substitute for testing the real provider and PostgreSQL.
- When using local models, inference is serialized within each local model service. GPU memory, model performance, and the workload mix still require separate testing.

### Manual backup and restore verification

Run `python3 scripts/backup.py` **on the Linux Docker host**, from this checkout, using Python 3.10+ and access to Docker Compose. It uses PostgreSQL utilities inside containers; no host PostgreSQL client or additional Python packages are needed. It reads the same Compose configuration and `.env` as the deployment. Set `--project-directory`, `--compose-file` and/or `--project-name` **before** the subcommand when using a non-default deployment.

**Backup scope:** a PostgreSQL custom-format dump (including accounts, session records, reports and migration history), the entire private media directory, and a manifest with table counts, migration versions and SHA-256 checksums. Media is located from the backend's bind mounts and `MEDIA_STORAGE_DIR` (default `/app/results/media`). Named-volume media storage is rejected rather than silently omitted. `.env`, API keys, model weights, system logs, browser-only drafts and live in-memory conversation state are **not** included; protect/recover configuration separately.

#### 1. Take a consistent backup

```bash
python3 scripts/backup.py backup --output /srv/mywellbeing-backups
```

The database must already be running. The command records which application services were running, stops those backend/frontend services (up to 120 seconds to drain), backs up the database and media together, then restarts only those previously running services and checks container health where configured. **Schedule an announced maintenance window: ongoing AI conversations can be interrupted and cannot resume after restart.** Do not run external database/media writers or other application instances during the snapshot. The database container itself stays running.

The command prints the completed directory, such as `/srv/mywellbeing-backups/backup-YYYYMMDDTHHMMSSZ-ID`. Output directories use mode `700`, files `600`; existing output directories must already be private. Failed snapshots remain in explicitly marked hidden `.partial` directories for inspection and are not reported as completed. There is no automatic deletion of old backups. Ordinary errors and Ctrl-C attempt to restart previously running services; a host crash or forced process kill cannot guarantee restart, so check `docker compose ps` after any interruption.

#### 2. Verify by actually restoring a disposable copy

Replace the example directory below with the path printed by the backup command:

```bash
BACKUP=/srv/mywellbeing-backups/backup-YYYYMMDDTHHMMSSZ-ID
python3 scripts/backup.py verify "$BACKUP" --scratch /srv/mywellbeing-restore-scratch
```

This verifies both payload checksums, safely unpacks media, creates a **disposable PostgreSQL container with no network or published ports**, and runs `pg_restore --exit-on-error`. It checks restored public-table counts and Alembic versions against the manifest and checks every database-referenced media file's existence, byte length and SHA-256. A failure returns a nonzero exit code. The source database, login sessions and live application are not changed by `verify`.

The disposable container/anonymous data volume and unpacked scratch copy are removed afterward. Ensure enough disk space for the backup, a restored database and unpacked media; run as an operator able to read the private source files and write restored files with ownership accessible to the backend. The test container uses the configured database image: keep the PostgreSQL major version compatible with the backup. Only restore trusted backups: SQL dumps execute SQL, and checksums detect corruption, not malicious tampering.

#### 3. Actual recovery: empty target only

Use a **clean recovery deployment/database**, ideally on another host, with the intended Compose configuration and matching/compatible application code. Do not initialize its schema with Alembic first. This tool deliberately cannot overwrite an existing database or media directory and never drops a database or removes an existing deployment volume.

```bash
docker compose up -d database
docker compose stop backend frontend
python3 scripts/backup.py restore "$BACKUP" \
  --scratch /srv/mywellbeing-restore-scratch --confirm-empty-target
```

`restore` requires both application services stopped, an empty database public schema, and an absent/empty media directory. It performs the disposable restore drill **before** writing to the target, restores the database in a single transaction, copies and verifies the media, and revokes all recovered login sessions. Users must sign in again; accounts and password hashes are restored to the snapshot, so password/account changes since that snapshot are not preserved. Administrator/participant password recovery remains available using the normal CLI.

Services intentionally remain stopped afterward. Inspect the result, apply later migrations if needed with `docker compose run --rm --no-deps backend alembic upgrade head`, then start the application and check `/health` plus a real sign-in/report read:

```bash
docker compose up -d backend frontend
docker compose ps
```

Database/media restoration is not one filesystem/database transaction. If an actual recovery fails after target writes begin, keep services stopped; the target may be partially restored. Preserve the original backup, inspect the failure, and retry only into a new empty target. Do not blindly rerun against or delete a populated target.

**Operational limits:** this is manual tooling, not an installed schedule. No retention deletion or off-host transfer is enabled. Backups contain sensitive data and are **not encrypted by the script**: use access-controlled encrypted storage and an approved encrypted off-host copy; a second folder on the same disk does not protect against disk loss. Avoid public/shared directories, Git and third-party uploads. Agree on backup frequency and retention separately.

Validation:

```bash
python -m pytest -q tests/test_backup.py
# Opt-in real PostgreSQL/Docker drill; creates and removes only isolated test resources
BACKUP_TEST_DOCKER=1 python -m pytest -q tests/test_backup.py
```

The integration test exercises the real CLI and migrated schema, backup permissions, disposable verification without modifying the source, empty-target recovery, account/password/report/transcript/media preservation, login revocation and corruption rejection. It does not call AI providers or use the deployment database.

## Environment Variables

| Variable | Purpose |
| --- | --- |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD` | PostgreSQL database credentials; set a strong local/deployment password |
| `DB_HOST`, `DB_PORT` | Database address (`127.0.0.1` locally, `database` in Compose) |
| `APP_ENV` | Runtime mode; development mode relaxes secure-cookie behavior for local HTTP |
| `DEV_TEST_USER_EMAIL` | Email used only by development account setup utilities |
| `CORS_ORIGINS` | Comma-separated trusted frontend origins |
| `BACKEND_API_URL` | Backend URL used server-side by the Next.js `/api/*` proxy; defaults to `http://127.0.0.1:8000` locally |
| `MEDIA_STORAGE_DIR` | Optional override for original uploaded-media storage directory |
| `MYWELLBEING_SYSTEM_LOG` | Optional override for backend system/workflow log path |
| `SURVEY_MODEL_PATH`, `SURVEY_MODEL_BACKEND` | Optional survey model path/backend overrides when the survey agent runs independently |
| `AI_MAX_ACTIVE` | Maximum active AI workflows per backend process; defaults to 4, minimum 1 |
| `AI_MAX_QUEUED` | Maximum waiting AI requests per process; defaults to 10, minimum 0 |
| `AI_QUEUE_TIMEOUT_SECONDS` | Maximum wait for an AI workflow slot in seconds; defaults to 120, must be positive |

## Data, Privacy, and Security

- Passwords are verified using Argon2id hashes. The browser receives a 14-day `HttpOnly`, `SameSite=Lax` cookie; production cookies are marked `Secure`. The database stores a hash of the random session token, not the token itself.
- Authenticated conversation, survey, and assessment requests are scoped to the signed-in user. `DEV_TEST_USER_EMAIL` does not grant API ownership.
- Original uploaded voice/video files are private files under `results/media/<session-id>/` by default. PostgreSQL stores ownership, media role, content type, byte size, SHA-256, and storage key. Temporary normalized files are removed after analysis. Media is not exposed as static web content.
- Reports, transcripts, and recordings may contain highly sensitive personal information. Before real-user or production use, establish consent, access controls, retention/deletion, encryption-at-rest, backup, incident-response, and operational monitoring policies. Protect `.env`, model files, logs, and `results/` accordingly.
- The application is an experimental wellbeing-support tool. Model output can be incorrect or incomplete; it is not a diagnosis, treatment recommendation, emergency service, or validated risk assessment.

## Tests and CI

Backend tests:

```bash
python -m pytest -q
```

Frontend checks, matching CI:

```bash
cd frontend/tdg-showcase-demo
npm ci
npx tsc --noEmit
npm run lint
npm run build
```

GitHub Actions runs backend tests and frontend type, lint, and production-build checks for pushes to `main`/`master` and pull requests. The release workflow reuses these checks before publishing and deployment. Tests do not require downloaded production model weights for their mocked/unit paths.

The backend CI runner is pinned to Ubuntu 24.04 for compatibility with the Python 3.10.19 build used by `actions/setup-python`.

## Image Publishing

Pushing a version tag such as `v0.2.0` triggers `.github/workflows/publish-images.yml`. The workflow runs the CI checks, builds and pushes backend and frontend images to GHCR with version and `latest` tags, then deploys that version to the production server.

Configure a GitHub Actions environment named `production` with these secrets:

| Secret | Value |
| --- | --- |
| `DEPLOY_HOST` | Server hostname or IP address |
| `DEPLOY_USER` | SSH account with permission to deploy |
| `DEPLOY_SSH_KEY` | Private SSH key for that account |
| `DEPLOY_KNOWN_HOSTS` | Verified SSH host-key line for the server |
| `DEPLOY_PATH` | Absolute server directory for the Compose deployment |

The server must have Docker Compose, a writable `.env` file containing production settings such as `DB_PASSWORD`, and the `models/` and `results/` directories required by the Compose bind mounts. Authenticate the server to GHCR once with a token that has `read:packages` access (`docker login ghcr.io`). The workflow copies the repository's `docker-compose.yml` into `DEPLOY_PATH`, pulls the tagged images, runs `alembic upgrade head`, records the deployed version as `IMAGE_TAG` in `.env`, and restarts the services without rebuilding them. Keep database and application secrets on the server; do not put them in GitHub Actions secrets unless the deployment needs them.

## Current Operational Limits

- Live conversation state is process-local and is not recoverable after a backend restart.
- There is no public sign-up route or general historical-session browsing API; the UI/API expose latest-report/latest-assessment reads.
- The Memory page currently uses demo fallback content until a corresponding authenticated API is implemented.
- The configured multimodal quantization requires CUDA, but the checked-in backend image installs CPU PyTorch.
- The safety object returned by assessment routes is placeholder data, not clinical screening.