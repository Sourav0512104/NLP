from contextlib import closing
import json
from pathlib import Path
import sqlite3
from typing import Any


def init_store(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection:
        with connection:
            connection.executescript("""
        CREATE TABLE IF NOT EXISTS benchmark_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            model_name TEXT NOT NULL,
            run_type TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            dataset_id TEXT NOT NULL,
            config_json TEXT NOT NULL,
            metrics_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS predictions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER NOT NULL,
            example_id TEXT NOT NULL,
            tier TEXT NOT NULL,
            question TEXT NOT NULL,
            supplied_schema TEXT NOT NULL,
            prompt TEXT NOT NULL,
            raw_response TEXT NOT NULL,
            parsed_schema_link TEXT NOT NULL,
            parsed_sql TEXT NOT NULL,
            reference_sql TEXT NOT NULL,
            verifier_json TEXT NOT NULL,
            execution_correct INTEGER,
            failure_category TEXT,
            metadata_json TEXT NOT NULL DEFAULT '{}',
            FOREIGN KEY(run_id) REFERENCES benchmark_runs(id)
        );
        """)
            cols = {row[1] for row in connection.execute("PRAGMA table_info(predictions)")}
            if "metadata_json" not in cols:
                connection.execute("ALTER TABLE predictions ADD COLUMN metadata_json TEXT NOT NULL DEFAULT '{}'")


def save_run(path: Path, model_name: str, run_type: str, dataset_id: str, config: dict, metrics: dict) -> int:
    init_store(path)
    with closing(sqlite3.connect(path)) as connection:
        with connection:
            cursor = connection.execute(
                "INSERT INTO benchmark_runs(model_name, run_type, dataset_id, config_json, metrics_json) VALUES (?, ?, ?, ?, ?)",
                (model_name, run_type, dataset_id, json.dumps(config), json.dumps(metrics)),
            )
            return cursor.lastrowid


def update_run_metrics(path: Path, run_id: int, metrics: dict) -> None:
    with closing(sqlite3.connect(path)) as connection:
        with connection:
            connection.execute(
                "UPDATE benchmark_runs SET metrics_json = ? WHERE id = ?",
                (json.dumps(metrics), run_id),
            )


def save_prediction(path: Path, run_id: int, prediction: dict) -> None:
    metadata = {
        "question_group": prediction.get("question_group"),
        "db_id": prediction.get("db_id"),
        "evidence": prediction.get("evidence"),
        "distractor_tables": prediction.get("distractor_tables", []),
        "removed_field": prediction.get("removed_field"),
        "unanswerable": prediction.get("unanswerable", False),
        "format_error": prediction.get("format_error", ""),
        "reference_execution": prediction.get("reference_execution"),
        "match_detail": prediction.get("match_detail"),
        "distractor_leakage": prediction.get("distractor_leakage", False),
        "leaked_distractors": prediction.get("leaked_distractors", []),
        "latency_ms": prediction.get("latency_ms"),
    }
    exec_val = prediction.get("execution_correct")
    exec_int = None if exec_val is None else (1 if exec_val else 0)
    with closing(sqlite3.connect(path)) as connection:
        with connection:
            connection.execute(
                """INSERT INTO predictions(
                    run_id, example_id, tier, question, supplied_schema, prompt, raw_response,
                    parsed_schema_link, parsed_sql, reference_sql, verifier_json,
                    execution_correct, failure_category, metadata_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    run_id,
                    prediction["example_id"],
                    prediction["tier"],
                    prediction["question"],
                    prediction["supplied_schema"],
                    prediction["prompt"],
                    prediction["raw_response"],
                    prediction["schema_link"],
                    prediction["sql"],
                    prediction["reference_sql"],
                    json.dumps(prediction["verifier"]),
                    exec_int,
                    prediction.get("failure_category"),
                    json.dumps(metadata),
                ),
            )


def list_runs(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    init_store(path)
    with closing(sqlite3.connect(path)) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """SELECT id, model_name, run_type, created_at, dataset_id, config_json, metrics_json
               FROM benchmark_runs
               ORDER BY id DESC"""
        ).fetchall()
        runs = []
        for row in rows:
            runs.append({
                "run_id": row["id"],
                "model_name": row["model_name"],
                "run_type": row["run_type"],
                "created_at": row["created_at"],
                "dataset_id": row["dataset_id"],
                "config": json.loads(row["config_json"]),
                "metrics": json.loads(row["metrics_json"]),
            })
        return runs


def get_run(path: Path, run_id: int) -> dict[str, Any] | None:
    if not path.exists():
        return None
    init_store(path)
    with closing(sqlite3.connect(path)) as connection:
        connection.row_factory = sqlite3.Row
        run_row = connection.execute(
            """SELECT id, model_name, run_type, created_at, dataset_id, config_json, metrics_json
               FROM benchmark_runs WHERE id = ?""",
            (run_id,),
        ).fetchone()
        if not run_row:
            return None

        pred_rows = connection.execute(
            """SELECT example_id, tier, question, supplied_schema, prompt, raw_response,
                      parsed_schema_link, parsed_sql, reference_sql, verifier_json,
                      execution_correct, failure_category, metadata_json
               FROM predictions WHERE run_id = ? ORDER BY id ASC""",
            (run_id,),
        ).fetchall()

        predictions = []
        for row in pred_rows:
            metadata = json.loads(row["metadata_json"] or "{}")
            exec_raw = row["execution_correct"]
            exec_bool = None if exec_raw is None else bool(exec_raw)
            predictions.append({
                "example_id": row["example_id"],
                "tier": row["tier"],
                "question": row["question"],
                "supplied_schema": row["supplied_schema"],
                "prompt": row["prompt"],
                "raw_response": row["raw_response"],
                "schema_link": row["parsed_schema_link"],
                "sql": row["parsed_sql"],
                "reference_sql": row["reference_sql"],
                "verifier": json.loads(row["verifier_json"]),
                "execution_correct": exec_bool,
                "failure_category": row["failure_category"],
                "question_group": metadata.get("question_group"),
                "db_id": metadata.get("db_id"),
                "evidence": metadata.get("evidence"),
                "distractor_tables": metadata.get("distractor_tables", []),
                "removed_field": metadata.get("removed_field"),
                "unanswerable": metadata.get("unanswerable", False),
                "format_error": metadata.get("format_error", ""),
                "reference_execution": metadata.get("reference_execution"),
                "match_detail": metadata.get("match_detail"),
                "distractor_leakage": metadata.get("distractor_leakage", False),
                "leaked_distractors": metadata.get("leaked_distractors", []),
                "latency_ms": metadata.get("latency_ms"),
            })

        return {
            "run_id": run_row["id"],
            "model_name": run_row["model_name"],
            "run_type": run_row["run_type"],
            "created_at": run_row["created_at"],
            "dataset_id": run_row["dataset_id"],
            "config": json.loads(run_row["config_json"]),
            "metrics": json.loads(run_row["metrics_json"]),
            "predictions": predictions,
        }
