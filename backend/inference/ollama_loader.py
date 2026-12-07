import requests

from backend.config import OLLAMA_MODEL
from .output_parser import parse_model_output
from .prompt_builder import build_prompt


class OllamaClient:
    def __init__(self, base_url: str, model: str = OLLAMA_MODEL):
        self.base_url = base_url.rstrip("/")
        self.model = model

    def health(self) -> dict:
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=3)
            response.raise_for_status()
            models = response.json().get("models", [])
            installed = [model.get("name", "") for model in models]
            model_available = self.model in installed or (":" not in self.model and f"{self.model}:latest" in installed)
            return {
                "available": model_available,
                "engine": "ollama",
                "url": self.base_url,
                "model": self.model,
                "installed_models": installed,
                "message": (
                    "Ollama is ready"
                    if model_available
                    else f"Ollama is running, but {self.model} is not installed. Run: ollama pull {self.model}"
                ),
            }
        except requests.ConnectionError as exc:
            return {
                "available": False,
                "engine": "ollama",
                "url": self.base_url,
                "model": self.model,
                "message": f"Cannot connect to Ollama at {self.base_url}. Start the Ollama app or service.",
                "detail": str(exc),
            }
        except requests.Timeout as exc:
            return {
                "available": False,
                "engine": "ollama",
                "url": self.base_url,
                "model": self.model,
                "message": f"Ollama at {self.base_url} did not respond within 3 seconds.",
                "detail": str(exc),
            }
        except requests.RequestException as exc:
            return {
                "available": False,
                "engine": "ollama",
                "url": self.base_url,
                "model": self.model,
                "message": f"Ollama health check failed: {exc}",
                "detail": str(exc),
            }

    def generate(self, question: str, schema_context: str, evidence: str | None = None) -> dict:
        prompt = build_prompt(question, schema_context, evidence=evidence)
        response = requests.post(
            f"{self.base_url}/api/chat",
            json={
                "model": self.model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": False,
                "options": {
                    "temperature": 0,
                    "top_p": 1,
                    "top_k": 1,
                    "num_predict": 512,
                    "seed": 42,
                },
            },
            timeout=180,
        )
        response.raise_for_status()
        raw = response.json().get("message", {}).get("content", "").strip()
        parsed = parse_model_output(raw)
        return {
            "prompt": prompt,
            "raw_response": raw,
            "schema_link": parsed["schema_link"],
            "sql": parsed["sql"],
            "format_error": parsed["format_error"],
            "model": self.model,
        }
