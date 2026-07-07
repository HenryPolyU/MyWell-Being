"""Conversation agent: simplest Qwen inference wrapper."""
from typing import Dict, Any, Optional
import os
import re


class ConversationAgent:
    def __init__(self, model_path: Optional[str] = None, agent_id: str = "conversation"):
        self.agent_id = agent_id
        self.model_path = model_path or os.path.join(os.getcwd(), "models", "Qwen3-4B")
        self.system_prompt = self._load_prompt()
        # Eagerly load model and tokenizer so the agent is ready before first input
        self.tokenizer = None
        self.model = None
        self._load_model()

    def _load_prompt(self) -> str:
        path = os.path.join(os.getcwd(), "prompts", "conversation_prompts.txt")
        starter = None
        if os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    content = f.read()
                lines = content.splitlines()
                kept = []
                for ln in lines:
                    stripped = ln.strip()
                    if stripped.upper().startswith("START:"):
                        try:
                            starter = stripped.split(":", 1)[1].strip()
                        except Exception:
                            starter = None
                        continue
                    if not stripped and kept:
                        break
                    if stripped:
                        kept.append(stripped)
                self.starter_question = starter or "Hi — how has your day been so far?"
                if kept:
                    return " ".join(kept[:2])
            except Exception:
                pass
        self.starter_question = "Hi — how has your day been so far?"
        return "You are a helpful conversational companion. Reply naturally and warmly."

    def generate_response(self, text: str, max_new_tokens: int = 256) -> Dict[str, Any]:
        if self.tokenizer is None or self.model is None:
            # model failed to load earlier
            return {"error": "model not loaded"}

        # special marker for agent-initiated start
        # briefness header to limit verbosity and avoid echoing prompts
        prompt_header = (
            "Respond in 1-2 short sentences and ask one friendly follow-up question. "
            "Do NOT repeat or restate the system prompt or guidelines. Keep it concise."
        )
        if text == "[INITIATE]":
            # return starter directly to avoid any chance of the model echoing internal prompts
            starter = getattr(self, "starter_question", None)
            if starter:
                return {"reply": starter, "raw_response": starter}
            prompt = f"{prompt_header}\n\n{self.system_prompt}\n\nCompanion:"
        else:
            prompt = f"{prompt_header}\n\n{self.system_prompt}\n\nUser: {text}\nCompanion:"
        inputs = self.tokenizer(prompt, return_tensors="pt", truncation=True, padding=True)
        device = self.model.device if hasattr(self.model, "device") else ("cuda" if __import__("torch").cuda.is_available() else "cpu")
        inputs = {k: v.to(device) for k, v in inputs.items()}

        try:
            output_ids = self.model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                do_sample=False,
                temperature=0.0,
                top_p=1.0,
                eos_token_id=self.tokenizer.eos_token_id,
                pad_token_id=self.tokenizer.pad_token_id,
            )
        except Exception as e:
            return {"error": f"generation failed: {e}"}

        input_len = inputs["input_ids"].shape[-1]
        raw = self.tokenizer.decode(output_ids[0][input_len:], skip_special_tokens=True)
        reply = self._clean_reply(raw)
        return {"reply": reply, "raw_response": raw}

    def _clean_reply(self, text: str) -> str:
        if not text:
            return ""
        # If the model generated role labels (User:, Companion:), extract only companion content
        # Prefer content after the first 'Companion:' marker
        marker = "Companion:"
        if marker in text:
            part = text.split(marker, 1)[1]
        else:
            part = text
        # truncate at any following 'User:' marker to avoid the model simulating the next user turn
        user_marker = "\nUser:"
        if user_marker in part:
            part = part.split(user_marker, 1)[0]
        cleaned = part.strip()
        # collapse repeated consecutive lines or sentences
        lines = []
        for line in cleaned.splitlines():
            if not lines or line.strip() != lines[-1].strip():
                lines.append(line)
        cleaned = "\n".join(lines).strip()
        sentences = re.split(r'(?<=[.!?])\s+', cleaned)
        deduped = []
        for sentence in sentences:
            if not sentence:
                continue
            if not deduped or sentence.strip() != deduped[-1].strip():
                deduped.append(sentence)
        return " ".join(deduped).strip()

    def _load_model(self) -> None:
        try:
            from transformers import AutoTokenizer, AutoModelForCausalLM
            import torch
            self.tokenizer = AutoTokenizer.from_pretrained(self.model_path, trust_remote_code=True)
            self.model = AutoModelForCausalLM.from_pretrained(
                self.model_path,
                trust_remote_code=True,
                device_map="auto",
                torch_dtype=(torch.bfloat16 if torch.cuda.is_available() else torch.float32),
            )
            self.model.eval()
        except Exception:
            # keep tokenizer/model as None to signal load failure
            self.tokenizer = None
            self.model = None

    def handle_message(self, message: Dict[str, Any]) -> Dict[str, Any]:
        # support initiating the conversation: message {"type":"start"}
        msg_type = message.get("type")
        if msg_type == "start":
            response = self.generate_response("[INITIATE]")
        else:
            text = message.get("text")
            if not text:
                return {"agent": self.agent_id, "error": "missing text"}
            response = self.generate_response(text)

        if "error" in response:
            return {"agent": self.agent_id, "error": response["error"], "raw_response": response.get("raw_response")}
        return {
            "agent": self.agent_id,
            "reply": response.get("reply"),
            "raw_response": response.get("raw_response"),
        }
