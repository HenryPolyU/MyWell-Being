import torch
import cv2
from PIL import Image
import time
from transformers import AutoModel, AutoTokenizer
import librosa
import os
from datetime import datetime, timezone
import json

# ================== Configuration ==================
MODEL_PATH = "./MiniCPM-o-4_5-BNB-Int4"
VIDEO_PATH = "./input/Tiffany Ong college is hard but nobody talks about it/video.mp4"
AUDIO_PATH = "./input/Tiffany Ong college is hard but nobody talks about it/audio.mp3" 

# ================== Load Model ==================
print("Loading model...")
tokenizer = AutoTokenizer.from_pretrained(MODEL_PATH, trust_remote_code=True)

model = AutoModel.from_pretrained(
    MODEL_PATH,
    trust_remote_code=True,
    attn_implementation="sdpa",
    torch_dtype=torch.bfloat16,
    device_map="auto",
    init_vision=True,
    init_audio=True,
    init_tts=False,
)
model.eval()

if hasattr(model, "init_tts"):
    try:
        model.init_tts()
    except Exception:
        pass

print("Model loaded successfully!\n")

# ================== Read Video and Extract Frames ==================
print(f"Reading video: {VIDEO_PATH}")
cap = cv2.VideoCapture(VIDEO_PATH)
fps = cap.get(cv2.CAP_PROP_FPS)
frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

frames = []
interval = max(int(fps * 1), 1)
max_duration = 60
max_frames = 60
max_new_tokens = 768

for i in range(0, frame_count, interval):
    if len(frames) >= max_frames:
        break
    cap.set(cv2.CAP_PROP_POS_FRAMES, i)
    ret, frame = cap.read()
    if ret:
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        pil_image = Image.fromarray(frame_rgb)
        frames.append(pil_image)

cap.release()
print(f"Extracted {len(frames)} frames from video")

# ================== Load Audio from m4a ==================
print(f"Loading audio from: {AUDIO_PATH}")

audio, sr = librosa.load(AUDIO_PATH, sr=16000, mono=True)

duration = len(audio) / sr
if duration > max_duration:
    audio = audio[: int(max_duration * 16000)]

print(f"Audio shape: {audio.shape}, duration: {len(audio)/16000:.2f}s")

# ================== Prepare Prompt ==================
def load_prompt(path):
    """Read prompt text from file and return as string."""
    with open(path, "r", encoding="utf-8") as f:
        return f.read()
    
# load prompt from file
prompt = load_prompt("prompts.txt")

# ================== Run Inference ==================
print("\nGenerating response...")
start_time = time.time()

msgs = [
    {"role": "user", "content": frames + [audio, prompt]}
]

with torch.no_grad():
    response = model.chat(
        msgs=msgs,
        tokenizer=tokenizer,
        sampling=True,
        temperature=0.7,
        max_new_tokens=max_new_tokens,
        use_image_id=False,
        max_slice_nums=1,
    )

end_time = time.time()

exp_result = {
        "config": {
            "max_duration": max_duration,
            "max_frames": max_frames,
            "max_new_tokens": max_new_tokens,
        },
        "timing": {
            "start_time": datetime.fromtimestamp(start_time, tz=timezone.utc).isoformat(),
            "end_time": datetime.fromtimestamp(end_time, tz=timezone.utc).isoformat(),
            "elapsed_seconds": end_time - start_time,
        },
        "model_response": response,
    }

def save_experiment_log(results_dir, exp_result):
    start_dt = datetime.fromisoformat(
        exp_result["timing"]["start_time"].replace("Z", "+00:00")
    )
    date_str = start_dt.strftime("%Y%m%d")

    os.makedirs(os.path.expanduser(results_dir), exist_ok=True)
    path = os.path.join(results_dir, f"{date_str}.log")

    with open(path, "a", encoding="utf-8") as f:
        f.write("=== EXPERIMENT ===\n")
        f.write("Config:\n")
        json.dump(exp_result["config"], f, ensure_ascii=False, indent=2)
        f.write("\n\n")

        f.write("Timing:\n")
        json.dump(exp_result["timing"], f, ensure_ascii=False, indent=2)
        f.write("\n\n")

        f.write("Model Response:\n")
        if isinstance(exp_result["model_response"], dict):
            json.dump(exp_result["model_response"], f, ensure_ascii=False, indent=2)
        else:
            f.write(str(exp_result["model_response"]))
        f.write("\n")
        f.write("=" * 80 + "\n\n")

results_dir = "./results"
save_experiment_log(results_dir, exp_result)

print("\n" + "=" * 60)
print("Model Response:")
print(response)
print("=" * 60)
print(f"Time taken: {end_time - start_time:.2f} seconds")