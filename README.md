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

## Architecture

```mermaid
flowchart LR
	Browser[Next.js browser app] -->|HTTP + auth cookie| API[FastAPI app]
	API --> ConversationText[Conversation text service: NVIDIA NIM or Qwen3]
	API --> SurveyText[Qwen3 survey text service]
	API --> Omni[Lazy multimodal service]
	API --> Graph[LangGraph workflows]
	Graph --> Perception[Perception and scoring]
	Perception --> Report[Report generation]
	API --> DB[(PostgreSQL)]
	API --> Files[(results/media and results)]
	API --> KB[PolyU resource retriever]
```

The backend creates the conversation and survey text services, their agents, and the knowledge retriever during application startup. Conversation and survey use the providers selected under `models.conversation` and `models.survey`; text assessment continues to use the local Qwen3 service under `models.text`. The multimodal model is wrapped in a lazy service and is loaded when an audio/video analysis first needs it. Conversation, assessment, and report steps are implemented in `inference/` and generally coordinated by LangGraph.

### Conversation Text Provider

Conversation and survey currently use NVIDIA NIM with `nvidia/nemotron-3.5-lightning-30b-a3b`. Set `NVIDIA_API_KEY` in the local `.env` file (start from `.env.example`); Docker Compose passes it to the backend container without adding `.env` to the image. To switch either agent back to the local model, change its provider (`models.conversation.provider` or `models.survey.provider`) in `config/config.yaml` to `qwen3`. The configured `path` selects the local Qwen3 weights. Text assessment continues to use `models.text` either way.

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
- Local model files at the configured paths; CUDA is required by the currently configured Qwen Omni `8bit` inference path
- For container use: Docker Engine and the Docker Compose plugin

## Models and Configuration

`config/config.yaml` selects the models and inference limits:

| Role | Current setting | Notes |
| --- | --- | --- |
| Text/conversation/survey | `Qwen3-4B-FP8` at `./models/Qwen3-4B-FP8` | Loaded during backend startup; used by text assessments too |
| Audio/video perception | `Qwen2.5-Omni-3B` at `./models/Qwen2.5-Omni-3B`, `quantization: 8bit` | Loaded on first multimodal request; this quantization requires CUDA |

Download model weights from the model publishers and put each repository's files in the configured directory. Candidate model repositories present in the project setup include:

| Model | Repository | Local directory |
| --- | --- | --- |
| Qwen3-4B-FP8 | [Qwen/Qwen3-4B-FP8](https://huggingface.co/Qwen/Qwen3-4B-FP8) | `models/Qwen3-4B-FP8` |
| Qwen2.5-Omni-3B | [Qwen/Qwen2.5-Omni-3B](https://huggingface.co/Qwen/Qwen2.5-Omni-3B) | `models/Qwen2.5-Omni-3B` |
| MiniCPM-o-4_5-BNB-Int4 | [ericleigh007/MiniCPM-o-4_5-BNB-Int4](https://huggingface.co/ericleigh007/MiniCPM-o-4_5-BNB-Int4) | `models/MiniCPM-o-4_5-BNB-Int4` |

Change `config/config.yaml` if selecting a different provider, path, quantization, generation length, frame count, or maximum media duration. `requirements-models.txt` contains optional local multimodal utility packages. The API limits each uploaded file to 250 MB and analysis duration to five minutes. The checked-in Dockerfile installs CPU PyTorch, so the default Compose image cannot run the configured CUDA-only Qwen Omni 8-bit path without a CUDA-capable image/runtime and matching dependencies. Text-only operation and multimodal GPU operation have different hardware requirements.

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

### 4. Run the backend

From the repository root, in one terminal:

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

Open `http://localhost:3000`. The conversation page is `/companion`; other routes include `/login`, `/welcome`, `/experience`, `/survey-intro`, `/survey`, `/assessment`, `/report`, and `/memory`. The frontend API base URL defaults to `http://localhost:8000` and can be changed with `NEXT_PUBLIC_API_BASE_URL` at build time.

## Docker Compose

Compose starts PostgreSQL, the API, and the frontend. The model directory is mounted read-only into the backend; results are stored in the repository's `results/` directory.

```bash
cp .env.example .env
# Edit .env and replace DB_PASSWORD with a local-only value.
docker compose up --build -d
docker compose exec backend alembic upgrade head
```

Open `http://localhost:3000`. The checked-in Compose/Docker setup is for local CPU-oriented development and does not provide a CUDA-enabled inference image. Configure a suitable GPU runtime and image before expecting the current Qwen Omni 8-bit voice/video route to work in containers. The published frontend image is currently built with `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000`; adjust that build argument for a remote deployment.

## Environment Variables

| Variable | Purpose |
| --- | --- |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD` | PostgreSQL database credentials; set a strong local/deployment password |
| `DB_HOST`, `DB_PORT` | Database address (`127.0.0.1` locally, `database` in Compose) |
| `APP_ENV` | Runtime mode; development mode relaxes secure-cookie behavior for local HTTP |
| `DEV_TEST_USER_EMAIL` | Email used only by development account setup utilities |
| `CORS_ORIGINS` | Comma-separated trusted frontend origins |
| `NEXT_PUBLIC_API_BASE_URL` | Frontend API origin, supplied at frontend build time |
| `MEDIA_STORAGE_DIR` | Optional override for original uploaded-media storage directory |
| `MYWELLBEING_SYSTEM_LOG` | Optional override for backend system/workflow log path |
| `SURVEY_MODEL_PATH`, `SURVEY_MODEL_BACKEND` | Optional survey model path/backend overrides when the survey agent runs independently |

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

GitHub Actions runs backend tests and frontend type, lint, and production-build checks for pushes to `main`/`master` and pull requests. Tests do not require downloaded production model weights for their mocked/unit paths.

## Image Publishing

Pushing a version tag such as `v0.2.0` triggers `.github/workflows/publish-images.yml`, which builds and pushes backend and frontend images to GHCR with version and `latest` tags. Publishing images does **not** deploy them to a server; deployment, GPU configuration, secrets, database migrations, and persistent storage remain operator responsibilities.

## Current Operational Limits

- Live conversation state is process-local and is not recoverable after a backend restart.
- There is no public sign-up route or general historical-session browsing API; the UI/API expose latest-report/latest-assessment reads.
- The Memory page currently uses demo fallback content until a corresponding authenticated API is implemented.
- The configured multimodal quantization requires CUDA, but the checked-in backend image installs CPU PyTorch.
- The safety object returned by assessment routes is placeholder data, not clinical screening.