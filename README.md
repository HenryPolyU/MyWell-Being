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

1. Create and activate a Python virtual environment.
2. Install Python dependencies:

```bash
pip install -r requirements.txt
```

3. Download the MiniCPM model files from:

https://huggingface.co/ericleigh007/MiniCPM-o-4_5-BNB-Int4/tree/main

4. Put the downloaded model files in:

models/MiniCPM-o-4_5-BNB-Int4

The repository uses this model for multimodal assessment.

5. Download the Qwen3 conversation model, `Qwen3-4B-FP8`, and put it in:

https://huggingface.co/Qwen/Qwen3-4B-FP8

```text
models/Qwen3-4B-FP8
```

The conversation backend loads this model at FastAPI startup. The configured
path is `conversation_model_path` in `config/config.yaml`.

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
npm install
npm run dev
```

Open the conversation UI at:

```text
http://localhost:3000/companion
```

The frontend sends live messages to FastAPI. When `Finish conversation and
generate report` is selected, the backend runs the Perception Agent and Report
Agent, then the frontend navigates to `/report`.