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

    return exp_result


def Conversation():
    conversation_prompt_path = os.environ.get(
        "CONVERSATION_PROMPT_PATH", str(PROJECT_ROOT / "prompts" / "deep_prompts_cbt.txt")
    )
    perception_prompt_path = os.environ.get(
        "PERCEPTION_PROMPT_PATH", str(PROJECT_ROOT / "prompts" / "perception_prompts.txt")
    )

    agent = ConversationAgent(
        prompt_file=conversation_prompt_path,
        perception_prompt_file=perception_prompt_path,
    )
    session_start = datetime.now(timezone.utc)
    print("Conversation agent CLI — type 'exit' to quit")
    # Agent initiates the conversation
    start_resp = agent.handle_message({"type": "start"})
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
            resp = agent.handle_message(msg)
            session_end = datetime.now(timezone.utc)
            if resp.get("error"):
                print("Perception error:", resp.get("error"))
            else:
                print("Perception:")
                print(resp.get("reply") or resp.get("raw_response"))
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
        resp = agent.handle_message(msg)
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
            with open(PROJECT_ROOT / "tests" / "test_inputs_positive_cbt.json", "r", encoding="utf-8") as f:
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
