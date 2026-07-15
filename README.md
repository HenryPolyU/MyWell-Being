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

The repository is configured to look for the default model in that folder.