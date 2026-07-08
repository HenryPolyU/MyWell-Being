from pathlib import Path
import warnings

from transformers import AutoModelForCausalLM, AutoTokenizer
from transformers.utils import logging as hf_logging


# Silence known third-party warnings that are noisy in this CLI flow.
warnings.filterwarnings(
    "ignore",
    message=r"Using a slow image processor as `use_fast` is unset and a slow processor was saved with this model.*",
    category=UserWarning,
)
warnings.filterwarnings(
    "ignore",
    message=r"The `seen_tokens` attribute is deprecated and will be removed in v4\.41.*",
    category=UserWarning,
)
warnings.filterwarnings(
    "ignore",
    message=r"_check_is_size will be removed in a future PyTorch release.*",
    category=FutureWarning,
)

# Suppress non-critical Transformers logger warnings (including warning_once output).
hf_logging.set_verbosity_error()


class ConversationAgent:
    def __init__(self, model_name_or_path: str | None = None, prompt_file: str | None = None):
        self.model_name_or_path = model_name_or_path or self._resolve_default_model_path()
        self.prompt_file = prompt_file
        self.system_prompt, self.start_message = self._load_prompt(prompt_file)
        self.history: list[tuple[str, str]] = []

        self.tokenizer = AutoTokenizer.from_pretrained(
            self.model_name_or_path,
            trust_remote_code=True,
            use_fast=True
        )
        self.model = AutoModelForCausalLM.from_pretrained(
            self.model_name_or_path,
            trust_remote_code=True,
            device_map="auto" if self._cuda_available() else None,
            attn_implementation="sdpa",
            use_cache=True,
        )
        self._supports_chat_api = callable(getattr(self.model, "chat", None))

    def _resolve_default_model_path(self) -> str:
        from os import getenv

        configured = getenv("CONVERSATION_MODEL_PATH")
        if configured:
            return configured

        default_from_config = Path(__file__).resolve().parents[1] / "config" / "config.yaml"
        if default_from_config.exists():
            try:
                import yaml

                payload = yaml.safe_load(default_from_config.read_text(encoding="utf-8")) or {}
                model_path = payload.get("model_path")
                if isinstance(model_path, str) and model_path.strip():
                    return model_path.strip()
            except Exception:
                pass

        return "./models/MiniCPM-o-4_5-BNB-Int4"

    def _cuda_available(self) -> bool:
        try:
            import torch

            return torch.cuda.is_available()
        except ImportError:
            return False

    def _load_prompt(self, prompt_file: str | None) -> tuple[str, str | None]:
        if prompt_file:
            path = Path(prompt_file)
        else:
            path = Path(__file__).resolve().parents[1] / "prompts" / "conversation_prompts.txt"

        if path.exists():
            text = path.read_text(encoding="utf-8").strip()
            if text.startswith("START:"):
                first_line, _, remaining = text.partition("\n")
                return remaining.strip(), first_line[len("START:") :].strip() or None
            return text, None

        default_prompt = (
            "You are a supportive companion. Reply clearly, directly, and without self-referential headers. "
            "Use short responses and do not echo role labels."
        )
        return default_prompt, None

    def _build_prompt(self, user_input: str, history: list[tuple[str, str]] | None = None) -> str:
        history_text = ""
        if history:
            pairs = []
            for user_message, reply in history:
                pairs.append(f"User: {user_message}\nCompanion: {reply}")
            history_text = "\n".join(pairs).strip()
            if history_text:
                history_text += "\n"

        return f"{self.system_prompt}\n\n{history_text}User: {user_input}\nCompanion:"

    def generate_response(
        self,
        user_input: str,
        history: list[tuple[str, str]] | None = None,
        max_new_tokens: int = 128,
    ) -> str:
        if self._supports_chat_api:
            msgs: list[dict] = [{"role": "system", "content": self.system_prompt}]
            if history:
                for old_user, old_reply in history:
                    msgs.append({"role": "user", "content": old_user})
                    msgs.append({"role": "assistant", "content": old_reply})
            msgs.append({"role": "user", "content": user_input})

            try:
                decoded = self.model.chat(
                    image=None,
                    msgs=msgs,
                    tokenizer=self.tokenizer,
                    omni_mode=False,
                    enable_thinking=False,
                    do_sample=True,
                    num_beams=1,
                    max_new_tokens=max_new_tokens,
                )
            except TypeError:
                decoded = self.model.chat(msgs=msgs, tokenizer=self.tokenizer, max_new_tokens=max_new_tokens)

            if isinstance(decoded, tuple):
                decoded = decoded[0]
            decoded = str(decoded).strip()
        else:
            prompt = self._build_prompt(user_input, history)
            inputs = self.tokenizer(prompt, return_tensors="pt")
            if not hasattr(self.model, "hf_device_map"):
                inputs = {key: value.to(self.model.device) for key, value in inputs.items()}
            input_ids = inputs["input_ids"]

            generate_kwargs = {
                "input_ids": input_ids,
                "max_new_tokens": max_new_tokens,
                "do_sample": True,
                "temperature": 0.0,
                "top_p": 1.0,
                "repetition_penalty": 1.05,
                "early_stopping": True,
            }
            attention_mask = inputs.get("attention_mask")
            if attention_mask is not None:
                generate_kwargs["attention_mask"] = attention_mask
            if self.tokenizer.eos_token_id is not None:
                generate_kwargs["eos_token_id"] = self.tokenizer.eos_token_id
            pad_token_id = self.tokenizer.eos_token_id or self.tokenizer.pad_token_id
            if pad_token_id is not None:
                generate_kwargs["pad_token_id"] = pad_token_id

            output_ids = self.model.generate(**generate_kwargs)
            response_ids = output_ids[0][input_ids.shape[-1] :]
            decoded = self.tokenizer.decode(response_ids, skip_special_tokens=True).strip()

        if decoded.startswith("Companion:"):
            decoded = decoded[len("Companion:") :].strip()
        if "User:" in decoded:
            decoded = decoded.split("User:")[0].strip()
        return decoded

    def get_start_message(self) -> str | None:
        return self.start_message

    def handle_message(self, message: dict) -> dict:
        try:
            msg = message or {}
            msg_type = msg.get("type")

            if msg_type == "start":
                greeting = self.get_start_message() or "Hey, how are you doing today?"
                return {"reply": greeting, "raw_response": greeting}

            if msg_type == "converse":
                user_text = (msg.get("text") or "").strip()
                if not user_text:
                    return {"error": "Missing 'text' for type='converse'."}

                reply = self.generate_response(user_text, history=self.history)
                self.history.append((user_text, reply))
                return {"reply": reply, "raw_response": reply}

            return {"error": "Unsupported message type. Use 'start' or 'converse'."}
        except Exception as exc:
            return {"error": str(exc)}


if __name__ == "__main__":
    import sys

    model_path = sys.argv[1] if len(sys.argv) > 1 else "qwen-1.0"
    agent = ConversationAgent(model_path)
    print("Start message:", agent.get_start_message())