import os
import json
import sys
import re
from pathlib import Path
from datetime import datetime, timezone

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from inference.conversation_agent import ConversationAgent
from inference.conversation_workflow import run_conversation_pipeline
from inference.perception_agent import PerceptionAgent
from inference.report_agent import ReportAgent


def test_perception_result_generates_report():
    perception_payload = {
        "evidence": [{
            "evidence_id": "E1",
            "observed_behavior": "The user described feeling tired after several late nights.",
        }],
        "pattern_mapping": {
            "energy": {
                "level": "low",
                "supporting_evidence_ids": ["E1"],
                "rationale": "The user reported sustained tiredness.",
            },
        },
        "audit_flags": [],
    }
    conversation_agent = ConversationAgent.__new__(ConversationAgent)
    conversation_agent.history = []

    class StubPerceptionAgent:
        def perceive_conversation(self, conversation, run_model):
            return {
                "raw_response": json.dumps(perception_payload),
                "model_response": perception_payload,
                "scores": {"energy": 35},
            }

    workflow_result = run_conversation_pipeline(
        conversation_agent=conversation_agent,
        perception_agent=StubPerceptionAgent(),
        report_agent=ReportAgent(),
        message={"type": "perceive"},
    )

    assert workflow_result["perception_result"]["evidence"][0]["evidence_id"] == "E1"
    assert "scores" in workflow_result
    assert "overall_summary" in workflow_result["report"]
    assert workflow_result["report"]["well_being_profile"][0]["dimension"] == "energy"


def test_deep_conversation_returns_progress_without_polluting_history():
    agent = ConversationAgent.__new__(ConversationAgent)
    agent.system_prompt = "deep CBT prompt"
    agent.history = []
    def run_model(*_args, **kwargs):
        if kwargs.get("max_new_tokens") == 8:
            return "ALLOW"
        return json.dumps({
            "phase": 2,
            "question_number": 3,
            "response": "That sounds important. What did you do next?",
        })

    agent._run_model = run_model

    result = run_conversation_pipeline(
        conversation_agent=agent,
        perception_agent=object(),
        report_agent=object(),
        message={"type": "converse", "text": "I avoided the practice questions.", "mode": "Deep"},
    )

    assert result["reply"] == "That sounds important. What did you do next?"
    assert result["workflow_step"] == {"phase": 2, "question_number": 3}
    assert agent.history == [
        ("I avoided the practice questions.", "That sounds important. What did you do next?")
    ]


def test_conversation_workflow_uses_web_search_and_returns_citations():
    class SearchTextService:
        last_search_citations = [{
            "name": "Research source",
            "source_name": "Web search",
            "source_url": "https://example.org/source",
            "verified_at": "Retrieved just now",
        }]

        def generate(self, **_kwargs):
            assert _kwargs["max_new_tokens"] == 8
            return "ALLOW"

        def generate_with_web_search(self, **_kwargs):
            return "A response grounded in current web sources."

    agent = ConversationAgent(text_service=SearchTextService())
    agent.history = []

    result = run_conversation_pipeline(
        conversation_agent=agent,
        perception_agent=object(),
        report_agent=object(),
        message={"type": "converse", "text": "What is the latest research?"},
    )

    assert result["reply"] == "A response grounded in current web sources."
    assert result["citations"] == SearchTextService.last_search_citations


def test_companion_modes_load_distinct_opening_messages():
    shallow_agent = ConversationAgent(
        text_service=object(),
        prompt_file=str(PROJECT_ROOT / "prompts" / "shallow_prompts.txt"),
    )
    deep_agent = ConversationAgent(
        text_service=object(),
        prompt_file=str(PROJECT_ROOT / "prompts" / "deep_prompts_cbt.txt"),
    )

    assert "good to see you" in shallow_agent.get_start_message().lower()
    assert "one step at a time" in deep_agent.get_start_message().lower()
    assert "what would you like to understand" in deep_agent.get_start_message().lower()


def _maybe_parse_json_text(value):
    if not isinstance(value, str):
        return value

    text = value.strip()
    if not text or text[0] not in "[{":
        return value

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Recover common malformed key token emitted by model output, e.g. >evidence":
        repaired = re.sub(r'([\{,]\s*)>([A-Za-z_][A-Za-z0-9_]*)"\s*:', r'\1"\2":', text)
        if repaired != text:
            try:
                return json.loads(repaired)
            except json.JSONDecodeError:
                pass
        return value


def save_experiment_log(results_dir, exp_result):
    start_dt = datetime.fromisoformat(
        exp_result["timing"]["start_time"].replace("Z", "+00:00")
    )
    date_str = start_dt.strftime("%Y%m%d")

    os.makedirs(os.path.expanduser(results_dir), exist_ok=True)
    path = os.path.join(results_dir, f"{date_str}.log")

    with open(path, "a", encoding="utf-8") as f:
        f.write("=== CONVERSATION PERCEPTION ===\n")

        f.write("Timing:\n")
        json.dump(exp_result["timing"], f, ensure_ascii=False, indent=2)
        f.write("\n\n")

        f.write("Conversation:\n")
        json.dump(exp_result["conversation"], f, ensure_ascii=False, indent=2)
        f.write("\n\n")

        if "scores" in exp_result:
            f.write("Scores:\n")
            json.dump(exp_result["scores"], f, ensure_ascii=False, indent=2)
            f.write("\n\n")

        f.write("Perception:\n")
        if isinstance(exp_result["model_response"], dict):
            json.dump(exp_result["model_response"], f, ensure_ascii=False, indent=2)
        else:
            f.write(str(exp_result["model_response"]))
        f.write("\n\n")

        if "report" in exp_result:
            f.write("Report:\n")
            json.dump(exp_result["report"], f, ensure_ascii=False, indent=2)
            f.write("\n")
        f.write("=" * 80 + "\n\n")


def save_conversation_turn(results_dir, entry):
    os.makedirs(results_dir, exist_ok=True)
    log_path = os.path.join(results_dir, "conversation.log")
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def build_conversation_perception_result(agent, session_start, session_end, perception_response):
    perception_text = perception_response.get("reply") or perception_response.get("raw_response")
    perception_value = _maybe_parse_json_text(perception_text)

    conversation = [
        {"user": user_text, "reply": reply_text}
        for user_text, reply_text in agent.history
    ]
    exp_result = {
        "timing": {
            "start_time": session_start.isoformat(),
            "end_time": session_end.isoformat(),
            "elapsed_seconds": (session_end - session_start).total_seconds(),
        },
        "conversation": conversation,
        "model_response": {
            "perception": perception_value,
        },
    }

    scores = perception_response.get("scores")
    if isinstance(scores, dict) and scores:
        exp_result["scores"] = scores

    report = perception_response.get("report")
    if isinstance(report, dict):
        exp_result["report"] = report

    return exp_result


def Conversation():
    conversation_prompt_path = os.environ.get(
        "CONVERSATION_PROMPT_PATH", str(PROJECT_ROOT / "prompts" / "shallow_prompts.txt")
    )
    perception_prompt_path = os.environ.get(
        "PERCEPTION_PROMPT_PATH", str(PROJECT_ROOT / "prompts" / "perception_prompts.txt")
    )

    agent = ConversationAgent(
        prompt_file=conversation_prompt_path,
    )
    perception_agent = PerceptionAgent(
        prompt_file=perception_prompt_path,
    )
    report_agent = ReportAgent()

    def run_message(message):
        return run_conversation_pipeline(
            conversation_agent=agent,
            perception_agent=perception_agent,
            report_agent=report_agent,
            message=message,
        )

    session_start = datetime.now(timezone.utc)
    print("Conversation agent CLI — type 'exit' to quit")
    # Agent initiates the conversation
    start_resp = run_message({"type": "start"})
    if start_resp.get("error"):
        print("Error starting conversation:", start_resp.get("error"))
    else:
        print("Companion:")
        print(start_resp.get("reply") or start_resp.get("raw_response"))

    def _run_turn(user_text, echo_user=True):
        user = user_text.strip()
        if not user:
            return False

        if echo_user:
            print(f"\nYou: {user}")

        if user.lower() in ("exit", "quit"):
            msg = {"type": "perceive", "text": user}
            resp = run_message(msg)
            session_end = datetime.now(timezone.utc)
            if resp.get("error"):
                print("Perception error:", resp.get("error"))
            else:
                print("Perception:")
                print(resp.get("reply") or resp.get("raw_response"))
                report = resp.get("report")
                if isinstance(report, dict):
                    print("Report:")
                    print(json.dumps(report, ensure_ascii=False, indent=2))
                exp_result = build_conversation_perception_result(
                    agent=agent,
                    session_start=session_start,
                    session_end=session_end,
                    perception_response=resp,
                )
                save_experiment_log(str(PROJECT_ROOT / "results"), exp_result)
            print("Goodbye.")
            return True

        start = datetime.now(timezone.utc)
        msg = {"type": "converse", "text": user}
        resp = run_message(msg)
        end = datetime.now(timezone.utc)

        elapsed = (end - start).total_seconds()

        if resp.get("error"):
            print("Error:", resp.get("error"))
            return False

        reply = resp.get("reply")
        raw = resp.get("raw_response")

        print("Companion:")
        if reply:
            print(reply)
        elif raw:
            print(raw)
        else:
            print(json.dumps(resp, ensure_ascii=False, indent=2))

        # append to log file
        try:
            entry = {
                "timestamp": start.isoformat(),
                "user": user,
                "reply": reply,
                "raw_response": raw,
                "elapsed_seconds": elapsed,
            }
            save_conversation_turn(str(PROJECT_ROOT / "results"), entry)
        except Exception:
            pass

        return False

    try:
        test_inputs = None
        try:
            with open(PROJECT_ROOT / "tests" / "test_inputs_positive.json", "r", encoding="utf-8") as f:
                data = json.load(f)
                test_inputs = data.get("test_inputs", [])
        except (FileNotFoundError, json.JSONDecodeError, OSError) as exc:
            print(f"Could not load any JSON file({exc}). Switching to interactive mode.")

        if isinstance(test_inputs, list):
            for item in test_inputs:
                user = item.get("input", "")
                _ = item.get("id", "N/A")
                should_exit = _run_turn(user, echo_user=True)
                if should_exit:
                    break
        else:
            while True:
                user = input("\nYou: ")
                should_exit = _run_turn(user, echo_user=False)
                if should_exit:
                    break

    except (KeyboardInterrupt, EOFError):
        print("\nExiting conversation.")
        sys.exit(0)


if __name__ == "__main__":
    Conversation()
