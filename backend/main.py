from contextlib import asynccontextmanager
import json
from pathlib import Path
import requests
import sqlglot
from sqlglot import exp
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from backend.config import CUSTOM_DB, BENCHMARK_STORE, CUSTOM_DATABASE_DIR, OLLAMA_BASE_URL, OLLAMA_MODEL, DATA_DIR
from backend.database.sample_database import create_sample_database
from backend.database.manager import DatabaseManager
from backend.database.benchmark_store import init_store, list_runs, get_run
from backend.schema_context.serializer import serialize_schema
from backend.schema_context.noise_generator import build_context
from backend.inference.model_loader import get_baseline_client
from backend.inference.ollama_loader import OllamaClient
from backend.verification.sql_verifier import verify_sql
from backend.evaluation.benchmark_runner import run_baseline, compare_execution_results
from backend.database.custom_database import create_custom_database
from backend.datasets.bird_loader import (
    inspect_bird_files,
    load_bird_records,
    download_bird_split,
    download_bird_database_archive,
    find_database_file,
)


ACTIVE_DATABASE = {"path": CUSTOM_DB, "id": "custom_demo"}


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
    relevant_tables: list[str] | None = None
    remove_field: str | None = None
    reference_sql: str | None = None
    evidence: str | None = None
    model: str | None = None


def _extract_tables_from_sql(sql: str | None, valid_table_names: set[str]) -> set[str]:
    if not sql:
        return set()
    try:
        parsed = sqlglot.parse(sql, read="sqlite")
        if not parsed or parsed[0] is None:
            return set()
        by_lower = {name.lower(): name for name in valid_table_names}
        found = set()
        for table in parsed[0].find_all(exp.Table):
            if table.name and table.name.lower() in by_lower:
                found.add(by_lower[table.name.lower()])
        return found
    except Exception:
        return set()


@app.get("/api/health")
def health():
    schema = DatabaseManager(ACTIVE_DATABASE["path"]).inspect()
    client = get_baseline_client()
    model_status = client.health()
    return {
        "database": "ready",
        "active_database_id": ACTIVE_DATABASE["id"],
        "table_count": len(schema.get("tables", [])),
        "baseline_model": model_status,
        "baseline_model_id": OLLAMA_MODEL,
        "inference_engine": "ollama",
    }


@app.get("/api/database/schema")
def database_schema():
    schema = DatabaseManager(ACTIVE_DATABASE["path"]).inspect()
    return {**schema, "active_database_id": ACTIVE_DATABASE["id"]}


class CustomDatabaseRequest(BaseModel):
    name: str
    tables: list[dict]


@app.get("/api/databases")
def list_databases():
    result = [{
        "id": "custom_demo",
        "name": "RobustSQL Demo",
        "path": str(CUSTOM_DB),
        "source": "built-in",
        "active": ACTIVE_DATABASE["id"] == "custom_demo",
    }]
    if CUSTOM_DATABASE_DIR.exists():
        for path in sorted(CUSTOM_DATABASE_DIR.glob("*.sqlite")):
            result.append({
                "id": path.stem,
                "name": path.stem.replace("_", " ").title(),
                "path": str(path),
                "source": "custom",
                "active": ACTIVE_DATABASE["id"] == path.stem,
            })
    return result


@app.post("/api/databases")
def add_database(request: CustomDatabaseRequest):
    if not request.tables:
        raise HTTPException(status_code=400, detail="At least one table is required")
    try:
        result = create_custom_database(CUSTOM_DATABASE_DIR, request.name, request.tables)
        ACTIVE_DATABASE["path"] = Path(result["path"])
        ACTIVE_DATABASE["id"] = result["id"]
        return {**result, "schema": DatabaseManager(ACTIVE_DATABASE["path"]).inspect()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/databases/{database_id}/select")
def select_database(database_id: str):
    if database_id == "custom_demo":
        ACTIVE_DATABASE["path"] = CUSTOM_DB
        ACTIVE_DATABASE["id"] = "custom_demo"
    else:
        path = CUSTOM_DATABASE_DIR / f"{database_id}.sqlite"
        if not path.exists():
            raise HTTPException(status_code=404, detail="Database not found")
        ACTIVE_DATABASE["path"] = path
        ACTIVE_DATABASE["id"] = database_id
    return {"selected": database_id, "schema": DatabaseManager(ACTIVE_DATABASE["path"]).inspect()}


@app.get("/api/evaluation/demo-queries")
def list_demo_queries():
    dataset_path = DATA_DIR / "evaluation" / "custom_demo.jsonl"
    if not dataset_path.exists():
        return {"queries": []}
    seen = set()
    queries = []
    for line in dataset_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        key = item.get("question_group") or item["question"]
        if key in seen:
            continue
        seen.add(key)
        queries.append({
            "id": item["id"],
            "question": item["question"],
            "reference_sql": item["reference_sql"],
            "relevant_tables": item.get("relevant_tables", []),
            "default_tier": item.get("tier", "T0"),
            "remove_field": item.get("removed_field"),
            "unanswerable": item.get("unanswerable", False),
        })
    return {"queries": queries}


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
    reference_sql = payload.get("reference_sql")
    evidence = payload.get("evidence")
    tier = payload.get("tier", "T0")
    remove_field = payload.get("remove_field")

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
    all_table_names = {t["name"] for t in schema["tables"]}
    relevant = _extract_tables_from_sql(reference_sql, all_table_names) or all_table_names

    context = build_context(
        schema["tables"],
        relevant,
        tier,
        remove_field=remove_field,
    )
    supplied_schema = serialize_schema(context["tables"])

    client = get_baseline_client()
    status = client.health()
    if not status["available"]:
        raise HTTPException(status_code=503, detail=status["message"])

    result = client.generate(question, supplied_schema, evidence=evidence)
    verifier = verify_sql(result["sql"], database_path, supplied_schema=supplied_schema)

    comparison = None
    if reference_sql:
        comparison = compare_execution_results(verifier.get("execution"), reference_sql, database_path)

    return {
        **result,
        "db_id": db_id,
        "tier": tier,
        "database_path": str(database_path),
        "relevant_tables": sorted(relevant),
        "distractors": context["added_distractors"],
        "removed_field": context["removed_field"],
        "supplied_schema": supplied_schema,
        "reference_sql": reference_sql,
        "verifier": verifier,
        "comparison": comparison,
    }


@app.post("/api/generate")
def generate(request: GenerateRequest):
    manager = DatabaseManager(ACTIVE_DATABASE["path"])
    schema = manager.inspect()
    all_table_names = {t["name"] for t in schema["tables"]}

    if request.relevant_tables:
        relevant = set(request.relevant_tables) & all_table_names
    elif request.reference_sql and not request.reference_sql.strip().upper().startswith("UNANSWERABLE"):
        relevant = _extract_tables_from_sql(request.reference_sql, all_table_names)
    else:
        default_demo = {"customers", "orders", "order_items", "products"}
        relevant = (default_demo & all_table_names) or all_table_names

    if not relevant:
        relevant = all_table_names

    context = build_context(
        schema["tables"],
        relevant,
        request.tier,
        remove_field=request.remove_field,
    )
    supplied_schema = serialize_schema(context["tables"])
    client = OllamaClient(OLLAMA_BASE_URL, request.model) if request.model else get_baseline_client()
    status = client.health()
    if not status["available"]:
        raise HTTPException(
            status_code=503,
            detail={
                "message": status["message"],
                "instructions": f"Install/start Ollama and run: ollama pull {OLLAMA_MODEL}",
            },
        )
    result = client.generate(request.question, supplied_schema, evidence=request.evidence)
    verifier = verify_sql(result["sql"], ACTIVE_DATABASE["path"], supplied_schema=supplied_schema)

    comparison = None
    if request.reference_sql:
        if request.reference_sql.strip().upper().startswith("UNANSWERABLE") or (
            request.tier == "T3" and context["removed_field"]
        ):
            abstained = str(result["sql"]).strip().upper().startswith("UNANSWERABLE")
            if request.reference_sql.strip().upper().startswith("UNANSWERABLE"):
                comparison = {
                    "execution_correct": abstained,
                    "match_detail": "correct_abstention" if abstained else "missed_abstention",
                    "reference_execution": None,
                }
            else:
                comp = compare_execution_results(
                    verifier.get("execution"),
                    request.reference_sql,
                    ACTIVE_DATABASE["path"],
                )
                if verifier.get("context_issues"):
                    comp["execution_correct"] = False
                    comp["match_detail"] = "outside_supplied_schema"
                elif abstained:
                    comp["execution_correct"] = True
                    comp["match_detail"] = "correct_abstention"
                comparison = comp
        else:
            comparison = compare_execution_results(
                verifier.get("execution"),
                request.reference_sql,
                ACTIVE_DATABASE["path"],
            )
            if verifier.get("context_issues"):
                comparison["execution_correct"] = False
                comparison["match_detail"] = "outside_supplied_schema"

    return {
        **result,
        "tier": request.tier,
        "relevant_tables": sorted(relevant),
        "supplied_schema": supplied_schema,
        "distractors": context["added_distractors"],
        "removed_field": context["removed_field"],
        "reference_sql": request.reference_sql,
        "verifier": verifier,
        "comparison": comparison,
    }


@app.post("/api/verify")
def verify(payload: dict):
    sql = payload.get("sql", "")
    supplied_schema = payload.get("supplied_schema")
    return verify_sql(sql, ACTIVE_DATABASE["path"], supplied_schema=supplied_schema)


@app.get("/api/benchmark/runs")
def benchmark_runs():
    return {"runs": list_runs(BENCHMARK_STORE)}


@app.get("/api/benchmark/runs/{run_id}")
def benchmark_run_detail(run_id: int):
    run = get_run(BENCHMARK_STORE, run_id)
    if not run:
        raise HTTPException(status_code=404, detail=f"Benchmark run {run_id} not found")
    return run


@app.post("/api/benchmark/baseline")
def baseline_benchmark(
    dataset: str = "data/evaluation/custom_demo.jsonl",
    run_type: str = "baseline",
    model: str | None = None,
):
    dataset_path = Path(dataset)
    if not dataset_path.is_absolute():
        dataset_path = Path(__file__).resolve().parent.parent / dataset_path
    if not dataset_path.exists():
        raise HTTPException(status_code=404, detail=f"Dataset not found: {dataset_path}")
    client = OllamaClient(OLLAMA_BASE_URL, model) if model else get_baseline_client()
    status = client.health()
    if not status["available"]:
        raise HTTPException(status_code=503, detail=status["message"])
    return run_baseline(
        client,
        ACTIVE_DATABASE["path"],
        BENCHMARK_STORE,
        dataset_path,
        dataset_id=dataset_path.stem,
        run_type=run_type,
    )


class BirdBenchmarkRequest(BaseModel):
    limit: int = 5
    split: str = "dev"
    run_type: str = "baseline"


@app.post("/api/benchmark/bird")
def bird_benchmark(request: BirdBenchmarkRequest):
    root = Path(__file__).resolve().parent.parent / "data" / "raw" / "bird"
    if not root.exists():
        raise HTTPException(status_code=404, detail="BIRD dataset is not prepared")
    try:
        records = load_bird_records(root, request.split)
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    client = get_baseline_client()
    status = client.health()
    if not status["available"]:
        raise HTTPException(status_code=503, detail=status["message"])

    eval_records = []
    selected = 0
    for idx, rec in enumerate(records):
        if selected >= request.limit:
            break
        db_id = rec.get("db_id")
        ref_sql = rec.get("SQL") or rec.get("query") or rec.get("sql")
        if not db_id or not ref_sql:
            continue
        db_path = find_database_file(root, db_id)
        if db_path is None:
            continue
        schema = DatabaseManager(db_path).inspect()
        all_names = {t["name"] for t in schema["tables"]}
        relevant = _extract_tables_from_sql(ref_sql, all_names) or all_names
        selected += 1
        group_key = f"bird-{rec.get('question_id', idx)}"
        for tier in ("T0", "T1", "T2"):
            ctx = build_context(schema["tables"], relevant, tier, seed=200 + idx)
            eval_records.append({
                "id": f"{group_key}-{tier}",
                "question_group": group_key,
                "db_id": db_id,
                "question": rec.get("question", ""),
                "evidence": rec.get("evidence"),
                "reference_sql": ref_sql,
                "tier": tier,
                "relevant_tables": sorted(relevant),
                "supplied_schema": serialize_schema(ctx["tables"]),
                "distractor_tables": ctx["added_distractors"],
                "removed_field": None,
                "unanswerable": False,
            })

    if not eval_records:
        raise HTTPException(
            status_code=404,
            detail="No matching BIRD SQLite databases found locally. Download Mini-Dev databases first.",
        )

    out_path = DATA_DIR / "evaluation" / f"bird_{request.split}_paired.jsonl"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as handle:
        for item in eval_records:
            handle.write(json.dumps(item) + "\n")

    return run_baseline(
        client,
        ACTIVE_DATABASE["path"],
        BENCHMARK_STORE,
        out_path,
        dataset_id=f"bird-{request.split}-paired",
        run_type=request.run_type,
    )
