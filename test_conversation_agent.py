import os
import json
import sys
from datetime import datetime, timezone
from inference.conversation_agent import ConversationAgent


def interactive_chat():
    agent = ConversationAgent()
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
                os.makedirs("./results", exist_ok=True)
                log_path = os.path.join("./results", "conversation.log")
                with open(log_path, "a", encoding="utf-8") as f:
                    entry = {
                        "timestamp": start.isoformat(),
                        "user": user,
                        "reply": reply,
                        "raw_response": raw,
                        "elapsed_seconds": elapsed,
                    }
                    f.write(json.dumps(entry, ensure_ascii=False) + "\n")
            except Exception:
                pass

    except (KeyboardInterrupt, EOFError):
        print("\nExiting chat.")
        sys.exit(0)


if __name__ == "__main__":
    interactive_chat()
