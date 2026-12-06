from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DATABASE_DIR = DATA_DIR / "databases"
ARTIFACTS_DIR = ROOT / "artifacts"
MODELS_DIR = ROOT / "models"
CUSTOM_DB = DATABASE_DIR / "robustsql_demo.sqlite"
BENCHMARK_STORE = ARTIFACTS_DIR / "robustsql.sqlite"
CUSTOM_DATABASE_DIR = DATABASE_DIR / "custom"

BASE_MODEL_ID = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5-coder:1.5b")
