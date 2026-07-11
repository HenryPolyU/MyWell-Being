import os
import json
import sys
from datetime import datetime, timezone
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
        return value


def save_experiment_log(results_dir, exp_result):
    start_dt = datetime.fromisoformat(
        exp_result["timing"]["start_time"].replace("Z", "+00:00")
    )
    date_str = start_dt.strftime("%Y%m%d")

    os.makedirs(os.path.expanduser(results_dir), exist_ok=True)
    path = os.path.join(results_dir, f"{date_str}.log")

    with open(path, "a", encoding="utf-8") as f:
        f.write("=== CONVERSATION ASSESSMENT ===\n")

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

        f.write("Assessment:\n")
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


def build_conversation_assessment_result(agent, session_start, session_end, assessment_response):
    assessment_text = assessment_response.get("reply") or assessment_response.get("raw_response")
    assessment_value = _maybe_parse_json_text(assessment_text)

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
            "assessment": assessment_value,
        },
    }

    scores = assessment_response.get("scores")
    if isinstance(scores, dict) and scores:
        exp_result["scores"] = scores

    return exp_result


def interactive_chat():
    agent = ConversationAgent()
    session_start = datetime.now(timezone.utc)
    print("Conversation agent CLI — type 'exit' to quit")
    # Agent initiates the conversation
    start_resp = agent.handle_message({"type": "start"})
    if start_resp.get("error"):
        print("Error starting conversation:", start_resp.get("error"))
    else:
        print("Companion:")
        print(start_resp.get("reply") or start_resp.get("raw_response"))
    try:
        while True:
            user = input("You: ").strip()
            if not user:
                continue
            if user.lower() in ("exit", "quit"):
                msg = {"type": "assess", "text": user}
                resp = agent.handle_message(msg)
                session_end = datetime.now(timezone.utc)
                if resp.get("error"):
                    print("Assessment error:", resp.get("error"))
                else:
                    print("Assessment:")
                    print(resp.get("reply") or resp.get("raw_response"))
                    exp_result = build_conversation_assessment_result(
                        agent=agent,
                        session_start=session_start,
                        session_end=session_end,
                        assessment_response=resp,
                    )
                    save_experiment_log("./results", exp_result)
                print("Goodbye.")
                break

            start = datetime.now(timezone.utc)
            msg = {"type": "converse", "text": user}
            resp = agent.handle_message(msg)
            end = datetime.now(timezone.utc)

            elapsed = (end - start).total_seconds()

            if resp.get("error"):
                print("Error:", resp.get("error"))
                continue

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
                save_conversation_turn("./results", entry)
            except Exception:
                pass

    except (KeyboardInterrupt, EOFError):
        print("\nExiting chat.")
        sys.exit(0)


if __name__ == "__main__":
    interactive_chat()
