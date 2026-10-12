"""Run one survey-routing request through the configured SurveyAgent service."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from inference.services import ModelManager
from inference.survey_agent import SurveyAgent


def main() -> int:
    payload_path = PROJECT_ROOT / "tests" / "test_inputs_survey_cbt_act_blend.json"
    payload = json.loads(payload_path.read_text(encoding="utf-8"))
    manager = ModelManager()
    try:
        settings = manager.config.get("models", {}).get("survey", {})
        agent = SurveyAgent(text_service=manager.survey_text_service())
        result = agent.route_from_payload(payload)
        model_result = agent._parse_json_dict(result.get("raw_model_response", ""))
        if not isinstance(model_result, dict):
            print("Survey model returned invalid JSON; a fallback route was used.")
            return 1
        print(f"Provider: {settings.get('provider', 'qwen3')}")
        print(json.dumps(result["routing"], ensure_ascii=False, indent=2))
        return 0
    finally:
        manager.close()


if __name__ == "__main__":
    raise SystemExit(main())
