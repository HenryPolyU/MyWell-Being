"""Check connectivity and authentication for the NVIDIA NIM API."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from dotenv import load_dotenv


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    load_dotenv(project_root / ".env")
    api_key = os.environ.get("NVIDIA_API_KEY", "").strip()
    if not api_key:
        print(
            "No NVIDIA_API_KEY found in the process environment or .env.",
            file=sys.stderr,
        )
        return 2

    endpoint = os.environ.get(
        "NVIDIA_NIM_BASE_URL", "https://integrate.api.nvidia.com/v1"
    ).rstrip("/")
    request = Request(
        f"{endpoint}/models",
        headers={"Authorization": f"Bearer {api_key}"},
    )

    try:
        with urlopen(request, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        if error.code in {401, 403}:
            print(f"NVIDIA NIM authentication failed (HTTP {error.code}).")
        else:
            print(f"NVIDIA NIM request failed (HTTP {error.code}).")
        return 1
    except (URLError, TimeoutError, json.JSONDecodeError) as error:
        print(f"Could not complete the NVIDIA NIM check: {error}")
        return 1
    finally:
        del api_key

    models = payload.get("data", []) if isinstance(payload, dict) else []
    print("NVIDIA NIM connection and authentication: OK (HTTP 200)")
    print(f"Models available: {len(models)}")
    for model in models:
        model_id = model.get("id") if isinstance(model, dict) else None
        if model_id:
            print(f"- {model_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())