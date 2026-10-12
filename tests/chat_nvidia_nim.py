"""Send one chat-completion request to the NVIDIA NIM Nemotron model."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from inference.conversation_agent import ConversationAgent
from inference.services import ModelManager


def main() -> int:
    manager = ModelManager()
    try:
        service = manager.conversation_text_service()
        agent = ConversationAgent(text_service=service)
        reply = agent.generate_response(
            "請用繁體中文簡短介紹你自己，並回答：2 加 3 等於多少？",
        )
    finally:
        manager.close()

    settings = manager.config.get("models", {}).get("conversation", {})
    print(f"Provider: {settings.get('provider', 'qwen3')}")
    print(f"Assistant: {reply}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())