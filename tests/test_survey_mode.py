"""Run survey routing from prepared survey input JSON."""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from inference.survey_agent import SurveyAgent


def main() -> None:
    agent = SurveyAgent(prompt_file=str(PROJECT_ROOT / "prompts" / "survey_prompts.txt"))
    result = agent.route_from_input_file(str(PROJECT_ROOT / "tests" / "test_inputs_survey_cbt_ipt_blend.json"))
    #output_path = agent.save_routing_result(result, str(PROJECT_ROOT / "results" / "survey_routing_result.json"))
    log_path = agent.save_routing_log(result, str(PROJECT_ROOT / "results"))

    print("Survey routing completed.")
    #print(f"Output saved to: {output_path}")
    print(f"Log saved to: {log_path}")
    print("Routing result:")
    print(result["routing"])


if __name__ == "__main__":
    main()
