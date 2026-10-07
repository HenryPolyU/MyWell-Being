## Overview

This repository contains the backend and experimental implementation for MyWellBeing. The system is intended to:
- ingest video clips from recorded materials,
- perform inference using video-based AI models,
- extract meaningful behavioral cues,
- and produce structured outputs for reporting and analysis.


## Tech Stack

- Python
- VideoLLM / multimodal model workflow
- Backend API service
- JSON-based structured outputs
- GitHub for version control

## Project Status

This project is currently under active development. The repository will continue to evolve as the backend pipeline, model integration, and reporting workflow are refined.

## TODO

- [x] Complete Shadow Conversation and Deep Conversation.
- [ ] Finish testing the CBT components.
- [x] Complete the frontend for the survey module.
- [ ] Quantize inference for Qwen-Omni models.
- [ ] Implement user data management and establish a database.
- [x] Automate deployment of published Docker images to a runtime environment.

## Getting Started

The project uses Python `3.10.19`, Node.js `20.20.2`, and npm `10.8.2`.

1. Create and activate a Python virtual environment.
2. Install Python dependencies:

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

3. Install optional dependencies for local multimodal model inference:

```bash
python -m pip install -r requirements-models.txt
```

set -a && . ./.env && set +a
DB_HOST=127.0.0.1 docker compose up -d database
DB_HOST=127.0.0.1 alembic upgrade head
4. Download the models and place them in the corresponding folders:

| Model | Download | Folder |
| --- | --- | --- |
| Qwen3-4B-FP8 | https://huggingface.co/Qwen/Qwen3-4B-FP8 | `models/Qwen3-4B-FP8` |
| Qwen2.5-Omni-3B | https://huggingface.co/Qwen/Qwen2.5-Omni-3B/tree/main | `models/Qwen2.5-Omni-3B` |
| MiniCPM-o-4_5-BNB-Int4 | https://huggingface.co/ericleigh007/MiniCPM-o-4_5-BNB-Int4/tree/main | `models/MiniCPM-o-4_5-BNB-Int4` |

The active text and multimodal models are selected in `config/config.yaml`.

## Run the Conversation App

The conversation UI uses the FastAPI backend on port `8000` and the Next.js
frontend on port `3000`. Start the backend first so it can load the configured
Qwen3 conversation model once during startup.

### Terminal 1: FastAPI Backend

From the repository root:

```bash
cd /path/to/MyWellBeing
source mywellbeing/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Wait until the terminal shows `Application startup complete`, then check:

```bash
curl http://127.0.0.1:8000/health
```

### Terminal 2: Next.js Frontend

Open a second terminal and run:

```bash
cd /path/to/MyWellBeing/frontend/tdg-showcase-demo
npm ci
npm run dev
```

Open the conversation UI at:

```text
http://localhost:3000/companion
```

The frontend sends live messages to FastAPI. When `Finish conversation and
generate report` is selected, the backend runs the Perception Agent and Report
Agent, then the frontend navigates to `/report`.

## Run with Docker Compose

Docker Compose runs PostgreSQL on port `5432`, the backend on port `8000`, and
the frontend on port `3000`. Create a local environment file before starting:

```bash
cp .env.example .env
# Edit .env and set a local DB_PASSWORD.
docker compose up --build
```

The database schema is versioned with Alembic. Apply updates after the database
service is healthy:

```bash
docker compose exec backend alembic upgrade head
```

This creates or updates the account, authentication-session, wellbeing-session,
report, and media metadata tables. Existing result files are not imported.

For local conversation ownership testing, set `APP_ENV=development` and
`DEV_TEST_USER_EMAIL=tdg@polyu.edu.hk` in `.env`, then create the test account
once:

```bash
set -a && . ./.env && set +a
APP_ENV=development DEV_TEST_USER_EMAIL=tdg@polyu.edu.hk DB_HOST=127.0.0.1 \
	python -m app.seed_test_user
```

The development-only test account receives an unknown random password hash;
set a local password interactively before testing login:

```bash
set -a && . ./.env && set +a
DB_HOST=127.0.0.1 python -m app.set_test_user_password
```

The API verifies passwords against Argon2id hashes and returns a 14-day,
HttpOnly, SameSite=Lax cookie. The database stores only the hash of the random
session token. `POST /auth/login`, `POST /auth/logout`, and `GET /auth/me` are
the backend authentication endpoints. Private conversation, survey, and
assessment APIs require the cookie and scope reads/writes to that authenticated
user. `DEV_TEST_USER_EMAIL` is no longer used by the API to assign ownership;
it is only used by the development account setup commands. Do not enable
development account setup in production.

Original voice/video uploads are stored as private files under
`results/media/<session-id>/`; PostgreSQL stores only their owner, media role,
content type, byte size, SHA-256, and storage key. Converted analysis files stay
temporary and are deleted after processing. The media directory is included in
the existing `results/` volume mount and is not served as static content. Before
production use, define retention/deletion, encryption-at-rest, backup, and
authenticated access policies for these sensitive files and records.

The backend image does not contain model weights. Place the downloaded models
under `models/` before starting Compose; the directory is mounted read-only at
`/app/models`. The image includes the Qwen Omni runtime utility selected in
`config/config.yaml`. Results are persisted in the local `results/` directory.

Open the conversation UI at `http://localhost:3000/companion`.

Pushing a release tag in the `vX.Y.Z` format builds and publishes both images
to GitHub Container Registry (GHCR). For example, pushing `v0.2.0` publishes
the `v0.2.0` and `latest` tags for `mywellbeing-backend` and
`mywellbeing-frontend`. The frontend image is built with
`NEXT_PUBLIC_API_BASE_URL=http://localhost:8000`.

Publishing images does not deploy them to a server. The Dockerfiles and Compose
setup remain available for local use or manual deployment.