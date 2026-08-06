"""Run survey routing from prepared survey input JSON."""
from inference.survey_agent import SurveyAgent


def main() -> None:
    agent = SurveyAgent(prompt_file="./prompts/survey_prompts.txt")
    result = agent.route_from_input_file("./tests/test_inputs_survey_stabilization_first_v4.json")
    #output_path = agent.save_routing_result(result, "./results/survey_routing_result.json")
    log_path = agent.save_routing_log(result, "./results")

    print("Survey routing completed.")
    #print(f"Output saved to: {output_path}")
    print(f"Log saved to: {log_path}")
    print("Routing result:")
    print(result["routing"])


if __name__ == "__main__":
    main()
