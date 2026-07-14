"""Simple FastAPI app stub that calls the inference engine."""
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from inference.perception_agent import InferenceEngine

app = FastAPI()
engine = InferenceEngine()


class RunRequest(BaseModel):
    video_path: str
    audio_path: str
    prompt_path: str


@app.post("/run")
def run_inference(req: RunRequest):
    try:
        result = engine.run(req.video_path, req.audio_path, req.prompt_path)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return result
