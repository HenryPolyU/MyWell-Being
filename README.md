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

Docker Compose runs the backend on port `8000` and the frontend on port `3000`:

```bash
docker compose up --build
```

The backend image does not contain model weights. Place the downloaded models
under `models/` before starting Compose; the directory is mounted read-only at
`/app/models`. The image includes the Qwen Omni runtime utility selected in
`config/config.yaml`. Results are persisted in the local `results/` directory.

Open the conversation UI at `http://localhost:3000/companion`.

## Publish Images to GHCR

The `docker-publish.yml` workflow builds both images on pull requests and
publishes them to GitHub Container Registry on pushes to `main`/`master` or
version tags such as `v1.0.0`. Pull requests never publish images.

On a deployment host, authenticate and pull the published images with:

```bash
echo "$GITHUB_TOKEN" | docker login ghcr.io -u YOUR_GITHUB_USERNAME --password-stdin
docker pull ghcr.io/henrypolyu/mywellbeing-backend:latest
docker pull ghcr.io/henrypolyu/mywellbeing-frontend:latest
```

The deployment host still needs the model directories mounted at
`/app/models`; the images contain application code and runtime dependencies,
not model weights.