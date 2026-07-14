import os
import json
from datetime import datetime, timezone
from inference.perception_agent import PerceptionAgent


def save_experiment_log(results_dir, exp_result):
    start_dt = datetime.fromisoformat(
        exp_result["timing"]["start_time"].replace("Z", "+00:00")
    )
    date_str = start_dt.strftime("%Y%m%d")

    os.makedirs(os.path.expanduser(results_dir), exist_ok=True)
    path = os.path.join(results_dir, f"{date_str}.log")

    with open(path, "a", encoding="utf-8") as f:
        f.write("=== EXPERIMENT ===\n")
        f.write("Input Paths:\n")
        json.dump(
            {
                "video_path": exp_result.get("video_path"),
                "audio_path": exp_result.get("audio_path"),
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
        f.write("\n\n")

        # f.write("Config:\n")
        # json.dump(exp_result["config"], f, ensure_ascii=False, indent=2)
        # f.write("\n\n")

        f.write("Timing:\n")
        json.dump(exp_result["timing"], f, ensure_ascii=False, indent=2)
        f.write("\n\n")

        if "scores" in exp_result:
            f.write("Scores:\n")
            json.dump(exp_result["scores"], f, ensure_ascii=False, indent=2)
            f.write("\n\n")

        f.write("Model Response:\n")
        if isinstance(exp_result["model_response"], dict):
            json.dump(exp_result["model_response"], f, ensure_ascii=False, indent=2)
        else:
            f.write(str(exp_result["model_response"]))
        f.write("\n")
        f.write("=" * 80 + "\n\n")


def assessment():
    video_path = os.environ.get("VIDEO_PATH", "./input/Tiffany Ong college is hard but nobody talks about it/video.mp4")
    audio_path = os.environ.get("AUDIO_PATH", "./input/Tiffany Ong college is hard but nobody talks about it/audio.m4a")
    prompt_path = os.environ.get("PROMPT_PATH", "./prompts/perception_prompts.txt")

    agent = PerceptionAgent()
    message = {
        "type": "perceive",
        "video_path": video_path,
        "audio_path": audio_path,
        "prompt_path": prompt_path,
    }

    resp = agent.handle_message(message)
    if "result" in resp:
        result = resp["result"]
    else:
        # Build a minimal error result so logging still works
        now = datetime.now(timezone.utc).isoformat()
        result = {
            "config": agent.config,
            "timing": {
                "start_time": now,
                "end_time": now,
                "elapsed_seconds": 0,
            },
            "model_response": {"error": resp.get("error", "unknown error")},
        }
    result["video_path"] = video_path
    result["audio_path"] = audio_path

    results_dir = "./results"
    save_experiment_log(results_dir, result)

    print("Result:")
    print(result)


if __name__ == "__main__":
    assessment()