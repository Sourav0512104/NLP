import json
from pathlib import Path
from backend.database.benchmark_store import save_run, save_prediction, update_run_metrics
from backend.verification.sql_verifier import verify_sql
from backend.config import OLLAMA_MODEL


def execute_sql(connection, sql: str):
    cursor = connection.cursor()
    cursor.execute(sql)
    return [dict(zip([d[0] for d in cursor.description], row)) for row in cursor.fetchall()]


def run_baseline(client, database_path: Path, store_path: Path, dataset_path: Path) -> dict:
    examples = []
    with dataset_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                examples.append(json.loads(line))

    run_id = save_run(
        store_path,
        OLLAMA_MODEL,
        "baseline",
        "robustsql-custom-v1",
        {"temperature": 0, "top_k": 1, "top_p": 1, "seed": 42},
        {},
    )

    predictions = []
    import sqlite3
    for example in examples:
        result = client.generate(example["question"], example["supplied_schema"])
        verifier = verify_sql(result["sql"], database_path)
        reference_result = None
        try:
            with sqlite3.connect(f"file:{database_path}?mode=ro", uri=True) as connection:
                reference_result = execute_sql(connection, example["reference_sql"])
        except Exception as exc:
            reference_result = {"error": str(exc)}

        execution_correct = None
        if reference_result is not None and verifier.get("execution"):
            execution_correct = verifier["execution"]["rows"] == reference_result

        if result["sql"].upper().startswith("UNANSWERABLE"):
            failure_category = "none" if example.get("unanswerable") else "false_abstain"
        elif verifier["valid"]:
            failure_category = "none" if execution_correct else "incorrect_execution"
        else:
            joined = " ".join(verifier["issues"]).lower()
            if "unknown table" in joined or "unknown column" in joined:
                failure_category = "schema_hallucination"
            elif "execution error" in joined:
                failure_category = "execution_error"
            else:
                failure_category = "verifier_failure"

        record = {
            "example_id": example["id"],
            "tier": example["tier"],
            "question": example["question"],
            "supplied_schema": example["supplied_schema"],
            "prompt": result["prompt"],
            "raw_response": result["raw_response"],
            "schema_link": result["schema_link"],
            "sql": result["sql"],
            "reference_sql": example["reference_sql"],
            "verifier": verifier,
            "execution_correct": execution_correct,
            "failure_category": failure_category,
        }
        save_prediction(store_path, run_id, record)
        predictions.append(record)

    correct = sum(1 for item in predictions if item["execution_correct"] is True)
    metrics = {
        "example_count": len(predictions),
        "execution_accuracy": correct / len(predictions) if predictions else 0,
        "schema_hallucination_rate": sum(item["failure_category"] == "schema_hallucination" for item in predictions) / len(predictions) if predictions else 0,
        "abstention_count": sum(str(item["sql"]).upper().startswith("UNANSWERABLE") for item in predictions),
    }
    update_run_metrics(store_path, run_id, metrics)
    return {"run_id": run_id, "metrics": metrics, "predictions": predictions}
