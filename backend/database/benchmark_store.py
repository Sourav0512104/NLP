import sqlite3
import json
from pathlib import Path


def init_store(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as connection:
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
            FOREIGN KEY(run_id) REFERENCES benchmark_runs(id)
        );
        """)


def save_run(path: Path, model_name: str, run_type: str, dataset_id: str, config: dict, metrics: dict) -> int:
    with sqlite3.connect(path) as connection:
        cursor = connection.execute(
            "INSERT INTO benchmark_runs(model_name, run_type, dataset_id, config_json, metrics_json) VALUES (?, ?, ?, ?, ?)",
            (model_name, run_type, dataset_id, json.dumps(config), json.dumps(metrics)),
        )
        return cursor.lastrowid


def update_run_metrics(path: Path, run_id: int, metrics: dict) -> None:
    with sqlite3.connect(path) as connection:
        connection.execute(
            "UPDATE benchmark_runs SET metrics_json = ? WHERE id = ?",
            (json.dumps(metrics), run_id),
        )


def save_prediction(path: Path, run_id: int, prediction: dict) -> None:
    with sqlite3.connect(path) as connection:
        connection.execute(
            """INSERT INTO predictions(
                run_id, example_id, tier, question, supplied_schema, prompt, raw_response,
                parsed_schema_link, parsed_sql, reference_sql, verifier_json,
                execution_correct, failure_category
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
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
                prediction.get("execution_correct"),
                prediction.get("failure_category"),
            ),
        )
