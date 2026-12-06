from backend.config import OLLAMA_BASE_URL, OLLAMA_MODEL
from .ollama_loader import OllamaClient


def get_baseline_client() -> OllamaClient:
    return OllamaClient(OLLAMA_BASE_URL, OLLAMA_MODEL)
