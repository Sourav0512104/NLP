from contextlib import asynccontextmanager
from pathlib import Path
import requests
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.config import CUSTOM_DB, BENCHMARK_STORE
from backend.config import CUSTOM_DATABASE_DIR
from backend.database.sample_database import create_sample_database
from backend.database.manager import DatabaseManager
from backend.database.benchmark_store import init_store
from backend.schema_context.serializer import serialize_schema
from backend.schema_context.noise_generator import build_context
from backend.inference.model_loader import get_baseline_client
from backend.config import OLLAMA_MODEL
from backend.verification.sql_verifier import verify_sql
from backend.evaluation.benchmark_runner import run_baseline
from backend.database.custom_database import create_custom_database
from backend.datasets.bird_loader import (
    inspect_bird_files,
    load_bird_records,
    download_bird_split,
    download_bird_database_archive,
    find_database_file,
)


ACTIVE_DATABASE = {"path": CUSTOM_DB}


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_sample_database(CUSTOM_DB)
    init_store(BENCHMARK_STORE)
    yield


app = FastAPI(title="RobustSQL", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class GenerateRequest(BaseModel):
    question: str
    tier: str = "T0"
    relevant_tables: list[str] = ["customers", "orders", "order_items", "products"]
    remove_field: str | None = None


@app.get("/api/health")
def health():
    manager = DatabaseManager(CUSTOM_DB)
    client = get_baseline_client()
    model_status = client.health()
    return {
        "database": "ready",
        "baseline_model": model_status,
        "baseline_model_id": OLLAMA_MODEL,
        "inference_engine": "ollama",
    }


@app.get("/api/database/schema")
def database_schema():
    return DatabaseManager(ACTIVE_DATABASE["path"]).inspect()


class CustomDatabaseRequest(BaseModel):
    name: str
    tables: list[dict]


@app.get("/api/databases")
def list_databases():
    result = [{"id": "custom_demo", "name": "RobustSQL Demo", "path": str(CUSTOM_DB), "source": "built-in"}]
    for path in sorted(CUSTOM_DATABASE_DIR.glob("*.sqlite")):
        result.append({
            "id": path.stem,
            "name": path.stem.replace("_", " ").title(),
            "path": str(path),
            "source": "custom",
        })
    return result


@app.post("/api/databases")
def add_database(request: CustomDatabaseRequest):
    if not request.tables:
        raise HTTPException(status_code=400, detail="At least one table is required")
    try:
        result = create_custom_database(CUSTOM_DATABASE_DIR, request.name, request.tables)
        ACTIVE_DATABASE["path"] = Path(result["path"])
        return {**result, "schema": DatabaseManager(ACTIVE_DATABASE["path"]).inspect()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/databases/{database_id}/select")
def select_database(database_id: str):
    if database_id == "custom_demo":
        ACTIVE_DATABASE["path"] = CUSTOM_DB
    else:
        path = CUSTOM_DATABASE_DIR / f"{database_id}.sqlite"
        if not path.exists():
            raise HTTPException(status_code=404, detail="Database not found")
        ACTIVE_DATABASE["path"] = path
    return {"selected": database_id, "schema": DatabaseManager(ACTIVE_DATABASE["path"]).inspect()}


@app.get("/api/datasets/bird/status")
def bird_status():
    root = Path(__file__).resolve().parent.parent / "data" / "raw" / "bird"
    if not root.exists():
        return {"available": False, "root": str(root), "message": "BIRD dataset is not prepared"}
    inspection = inspect_bird_files(root)
    return {
        "available": bool(inspection["metadata_files"] or inspection["database_files"]),
        "root": str(root),
        "metadata_files": inspection["metadata_files"],
        "database_files": inspection["database_files"],
    }


class BirdDownloadRequest(BaseModel):
    split: str | None = None
    archive: str | None = None


@app.post("/api/datasets/bird/download")
def download_bird(request: BirdDownloadRequest):
    root = Path(__file__).resolve().parent.parent / "data" / "raw" / "bird"
    downloaded = {}
    try:
        if request.split:
            downloaded["split"] = download_bird_split(root / "metadata", request.split)
        if request.archive:
            downloaded["archive"] = download_bird_database_archive(root / "databases", request.archive)
    except (ValueError, requests.RequestException) as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {**downloaded, "status": bird_status()}


@app.get("/api/datasets/bird/samples")
def bird_samples(limit: int = 10, split: str = "dev"):
    root = Path(__file__).resolve().parent.parent / "data" / "raw" / "bird"
    if not root.exists():
        raise HTTPException(status_code=404, detail="BIRD dataset is not prepared")
    try:
        records = load_bird_records(root, split)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    samples = []
    for record in records[:limit]:
        samples.append({
            "question_id": record.get("question_id"),
            "db_id": record.get("db_id"),
            "question": record.get("question"),
            "evidence": record.get("evidence"),
            "sql": record.get("SQL") or record.get("query") or record.get("sql"),
        })
    return {"count": len(samples), "samples": samples}


@app.post("/api/datasets/bird/inference")
def bird_inference(payload: dict):
    question = payload.get("question")
    db_id = payload.get("db_id")
    if not question or not db_id:
        raise HTTPException(status_code=400, detail="question and db_id are required")
    root = Path(__file__).resolve().parent.parent / "data" / "raw" / "bird"
    database_path = find_database_file(root, db_id)
    if database_path is None:
        raise HTTPException(
            status_code=404,
            detail=f"BIRD database '{db_id}' is not downloaded. Download the Mini-Dev databases first.",
        )
    manager = DatabaseManager(database_path)
    schema = manager.inspect()
    supplied_schema = serialize_schema(schema["tables"])
    client = get_baseline_client()
    status = client.health()
    if not status["available"]:
        raise HTTPException(status_code=503, detail=status["message"])
    result = client.generate(question, supplied_schema)
    verifier = verify_sql(result["sql"], database_path)
    return {
        **result,
        "db_id": db_id,
        "database_path": str(database_path),
        "supplied_schema": supplied_schema,
        "verifier": verifier,
    }


@app.post("/api/generate")
def generate(request: GenerateRequest):
    manager = DatabaseManager(ACTIVE_DATABASE["path"])
    schema = manager.inspect()
    context = build_context(
        schema["tables"],
        set(request.relevant_tables),
        request.tier,
        remove_field=request.remove_field,
    )
    supplied_schema = serialize_schema(context["tables"])
    client = get_baseline_client()
    status = client.health()
    if not status["available"]:
        raise HTTPException(
            status_code=503,
            detail={
                "message": status["message"],
                "instructions": f"Install/start Ollama and run: ollama pull {OLLAMA_MODEL}",
            },
        )
    result = client.generate(request.question, supplied_schema)
    verifier = verify_sql(result["sql"], ACTIVE_DATABASE["path"])
    return {
        **result,
        "tier": request.tier,
        "supplied_schema": supplied_schema,
        "distractors": context["added_distractors"],
        "removed_field": context["removed_field"],
        "verifier": verifier,
    }


@app.post("/api/verify")
def verify(payload: dict):
    sql = payload.get("sql", "")
    return verify_sql(sql, ACTIVE_DATABASE["path"])


@app.post("/api/benchmark/baseline")
def baseline_benchmark(dataset: str = "data/evaluation/custom_demo.jsonl"):
    from pathlib import Path
    dataset_path = Path(dataset)
    if not dataset_path.is_absolute():
        dataset_path = Path(__file__).resolve().parent.parent / dataset_path
    if not dataset_path.exists():
        raise HTTPException(status_code=404, detail=f"Dataset not found: {dataset_path}")
    client = get_baseline_client()
    status = client.health()
    if not status["available"]:
        raise HTTPException(status_code=503, detail=status["message"])
    return run_baseline(client, ACTIVE_DATABASE["path"], BENCHMARK_STORE, dataset_path)
