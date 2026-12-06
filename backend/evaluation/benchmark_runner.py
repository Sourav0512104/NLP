from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import time
from typing import Any

import sqlglot
from sqlglot import exp

from backend.config import OLLAMA_MODEL
from backend.database.benchmark_store import save_prediction, save_run, update_run_metrics
from backend.datasets.bird_loader import find_database_file
from backend.verification.sql_verifier import verify_sql


_FIELD_TABLE = re.compile(r"([A-Za-z_][\w$]*)\.[A-Za-z_][\w$]*")


def execute_sql(connection: sqlite3.Connection, sql: str, max_rows: int = 500) -> dict[str, Any]:
    """Execute a read-only SQL query and return columns, rows, and truncation metadata."""
    cursor = connection.cursor()
    cursor.execute(sql)
    fetched = cursor.fetchmany(max_rows + 1)
    truncated = len(fetched) > max_rows
    trimmed = fetched[:max_rows]
    columns = [d[0] for d in cursor.description] if cursor.description else []
    rows = [dict(zip(columns, row)) for row in trimmed]
    return {"columns": columns, "rows": rows, "row_count": len(rows), "truncated": truncated}


def _normalize_cell(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 4)
    if isinstance(value, str):
        return value.strip()
    return value


def _rows_to_tuples(execution: dict[str, Any]) -> list[tuple[Any, ...]]:
    columns = execution.get("columns") or []
    rows = execution.get("rows") or []
    if not columns and rows:
        columns = list(rows[0].keys())
    return [tuple(_normalize_cell(row.get(col)) for col in columns) for row in rows]


def _requires_order(reference_sql: str) -> bool:
    try:
        parsed = sqlglot.parse(reference_sql, read="sqlite")
        if parsed and parsed[0] is not None:
            return parsed[0].args.get("order") is not None
    except Exception:
        return "order by" in reference_sql.lower()
    return False


def _has_projected_subset_match(
    pred_tuples: list[tuple[Any, ...]],
    ref_tuples: list[tuple[Any, ...]],
    ordered: bool,
) -> bool:
    """Check if extra columns in pred_tuples explain a column-count mismatch."""
    if not pred_tuples or not ref_tuples:
        return False
    pred_width = len(pred_tuples[0])
    ref_width = len(ref_tuples[0])
    if pred_width <= ref_width or len(pred_tuples) != len(ref_tuples):
        return False
    if pred_width > 12 or ref_width == 0:
        return False
    from itertools import combinations

    for indices in combinations(range(pred_width), ref_width):
        projected = [tuple(row[i] for i in indices) for row in pred_tuples]
        if ordered:
            if projected == ref_tuples:
                return True
        elif Counter(projected) == Counter(ref_tuples):
            return True
    return False


def compare_execution_results(
    pred_execution: dict[str, Any] | None,
    reference_sql: str,
    database_path: Path,
    max_rows: int = 500,
) -> dict[str, Any]:
    """Compare predicted execution output with reference SQL output using BIRD-style tuple matching."""
    if not reference_sql or reference_sql.strip().upper().startswith("UNANSWERABLE"):
        return {"execution_correct": None, "match_detail": "unanswerable_reference", "reference_execution": None}

    try:
        with closing(sqlite3.connect(f"file:{database_path}?mode=ro", uri=True)) as connection:
            ref_execution = execute_sql(connection, reference_sql, max_rows=max_rows)
    except Exception as exc:
        return {
            "execution_correct": None,
            "match_detail": "reference_sql_error",
            "reference_execution": {"error": str(exc), "columns": [], "rows": [], "row_count": 0},
        }

    if not pred_execution:
        return {"execution_correct": False, "match_detail": "no_predicted_execution", "reference_execution": ref_execution}

    pred_tuples = _rows_to_tuples(pred_execution)
    ref_tuples = _rows_to_tuples(ref_execution)
    ordered = _requires_order(reference_sql)

    if pred_tuples == ref_tuples:
        return {"execution_correct": True, "match_detail": "exact", "reference_execution": ref_execution}

    if not ordered and Counter(pred_tuples) == Counter(ref_tuples):
        return {"execution_correct": True, "match_detail": "order_insensitive_match", "reference_execution": ref_execution}

    if ordered and Counter(pred_tuples) == Counter(ref_tuples):
        return {"execution_correct": False, "match_detail": "wrong_order", "reference_execution": ref_execution}

    pred_width = len(pred_execution.get("columns") or [])
    ref_width = len(ref_execution.get("columns") or [])
    if pred_width != ref_width:
        if _has_projected_subset_match(pred_tuples, ref_tuples, ordered):
            return {"execution_correct": False, "match_detail": "extra_columns", "reference_execution": ref_execution}
        detail = "extra_columns" if pred_width > ref_width else "missing_columns"
        return {"execution_correct": False, "match_detail": detail, "reference_execution": ref_execution}

    if len(pred_tuples) != len(ref_tuples):
        return {"execution_correct": False, "match_detail": "row_count_mismatch", "reference_execution": ref_execution}

    return {"execution_correct": False, "match_detail": "value_mismatch", "reference_execution": ref_execution}


def extract_schema_link_tables(schema_link: str) -> set[str]:
    if not schema_link or schema_link.strip().upper().startswith("UNANSWERABLE"):
        return set()
    return {match.lower() for match in _FIELD_TABLE.findall(schema_link)}


def classify_failure(
    sql: str,
    unanswerable: bool,
    verifier: dict[str, Any],
    execution_correct: bool | None,
) -> str:
    """Assign a mutually exclusive failure category for diagnostic reporting."""
    abstained = bool(sql and sql.strip().upper().startswith("UNANSWERABLE"))
    if unanswerable:
        return "none" if abstained else "missed_abstention"
    if abstained:
        return "false_abstention"
    if not sql or not sql.strip():
        return "empty_response"
    if verifier.get("valid"):
        return "none" if execution_correct else "wrong_result"

    joined = " ".join(verifier.get("issues", [])).lower()
    if "unknown table" in joined or "unknown column" in joined or "outside supplied schema" in joined:
        return "schema_hallucination"
    if "parse error" in joined or "could not be parsed" in joined or "only select" in joined:
        return "syntax_error"
    if "execution error" in joined:
        return "execution_error"
    return "verifier_failure"


def _compute_tier_metrics(items: list[dict[str, Any]]) -> dict[str, Any]:
    total = len(items)
    if total == 0:
        return {
            "count": 0,
            "execution_accuracy": 0.0,
            "schema_hallucination_rate": 0.0,
            "distractor_leakage_rate": 0.0,
            "abstention_rate": 0.0,
            "format_error_rate": 0.0,
        }
    correct = sum(1 for item in items if item["execution_correct"] is True)
    hallucinations = sum(1 for item in items if item["failure_category"] == "schema_hallucination")
    leakages = sum(1 for item in items if item.get("distractor_leakage"))
    abstentions = sum(1 for item in items if str(item["sql"]).strip().upper().startswith("UNANSWERABLE"))
    format_errors = sum(1 for item in items if item.get("format_error"))
    return {
        "count": total,
        "execution_accuracy": correct / total,
        "schema_hallucination_rate": hallucinations / total,
        "distractor_leakage_rate": leakages / total,
        "abstention_rate": abstentions / total,
        "format_error_rate": format_errors / total,
    }


def run_baseline(
    client,
    database_path: Path,
    store_path: Path,
    dataset_path: Path,
    dataset_id: str | None = None,
    run_type: str = "baseline",
) -> dict[str, Any]:
    examples = []
    with dataset_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                examples.append(json.loads(line))

    resolved_dataset_id = dataset_id or dataset_path.stem
    run_id = save_run(
        store_path,
        getattr(client, "model", OLLAMA_MODEL),
        run_type,
        resolved_dataset_id,
        {"temperature": 0, "top_k": 1, "top_p": 1, "seed": 42, "dataset_path": str(dataset_path)},
        {},
    )

    bird_root = Path(__file__).resolve().parent.parent.parent / "data" / "raw" / "bird"
    predictions = []
    for example in examples:
        example_db = database_path
        if example.get("db_id"):
            found = find_database_file(bird_root, example["db_id"])
            if found is not None:
                example_db = found

        started = time.perf_counter()
        result = client.generate(
            example["question"],
            example["supplied_schema"],
            evidence=example.get("evidence"),
        )
        latency_ms = round((time.perf_counter() - started) * 1000, 1)

        verifier = verify_sql(
            result["sql"],
            example_db,
            supplied_schema=example["supplied_schema"],
        )

        unanswerable = bool(
            example.get("unanswerable")
            or str(example.get("reference_sql", "")).strip().upper().startswith("UNANSWERABLE")
        )
        abstained = str(result["sql"]).strip().upper().startswith("UNANSWERABLE")

        if unanswerable:
            execution_correct = abstained
            match_detail = "correct_abstention" if abstained else "missed_abstention"
            reference_execution = None
        else:
            comparison = compare_execution_results(
                verifier.get("execution"),
                example["reference_sql"],
                example_db,
            )
            execution_correct = comparison["execution_correct"]
            match_detail = comparison["match_detail"]
            reference_execution = comparison["reference_execution"]
            if verifier.get("context_issues"):
                execution_correct = False
                match_detail = "outside_supplied_schema"

        failure_category = classify_failure(
            result["sql"],
            unanswerable,
            verifier,
            execution_correct,
        )

        distractor_tables = [t.lower() for t in example.get("distractor_tables", [])]
        distractor_set = set(distractor_tables)
        referenced_in_sql = {t.lower() for t in verifier.get("referenced_tables", [])}
        referenced_in_link = extract_schema_link_tables(result.get("schema_link", ""))
        leaked_distractors = sorted((referenced_in_sql | referenced_in_link) & distractor_set)

        record = {
            "example_id": example["id"],
            "question_group": example.get("question_group"),
            "db_id": example.get("db_id"),
            "tier": example["tier"],
            "question": example["question"],
            "evidence": example.get("evidence"),
            "supplied_schema": example["supplied_schema"],
            "distractor_tables": example.get("distractor_tables", []),
            "removed_field": example.get("removed_field"),
            "unanswerable": unanswerable,
            "prompt": result["prompt"],
            "raw_response": result["raw_response"],
            "schema_link": result["schema_link"],
            "sql": result["sql"],
            "format_error": result.get("format_error", ""),
            "reference_sql": example["reference_sql"],
            "verifier": verifier,
            "reference_execution": reference_execution,
            "execution_correct": execution_correct,
            "match_detail": match_detail,
            "failure_category": failure_category,
            "distractor_leakage": bool(leaked_distractors),
            "leaked_distractors": leaked_distractors,
            "latency_ms": latency_ms,
        }
        save_prediction(store_path, run_id, record)
        predictions.append(record)

    total = len(predictions)
    correct = sum(1 for item in predictions if item["execution_correct"] is True)
    answerable_items = [item for item in predictions if not item["unanswerable"]]
    unanswerable_items = [item for item in predictions if item["unanswerable"]]
    noisy_items = [item for item in predictions if item["distractor_tables"]]

    per_tier: dict[str, Any] = {}
    for tier in ("T0", "T1", "T2", "T3"):
        tier_items = [item for item in predictions if item["tier"] == tier]
        if tier_items:
            per_tier[tier] = _compute_tier_metrics(tier_items)

    failure_breakdown = dict(Counter(item["failure_category"] for item in predictions))
    t0_acc = per_tier.get("T0", {}).get("execution_accuracy")
    t2_acc = per_tier.get("T2", {}).get("execution_accuracy")
    noise_drop = (t0_acc - t2_acc) if (t0_acc is not None and t2_acc is not None) else None

    metrics = {
        "example_count": total,
        "execution_accuracy": correct / total if total else 0.0,
        "answerable_execution_accuracy": (
            sum(1 for item in answerable_items if item["execution_correct"] is True) / len(answerable_items)
            if answerable_items
            else 0.0
        ),
        "t3_abstention_accuracy": (
            sum(1 for item in unanswerable_items if item["execution_correct"] is True) / len(unanswerable_items)
            if unanswerable_items
            else None
        ),
        "schema_hallucination_rate": (
            sum(1 for item in predictions if item["failure_category"] == "schema_hallucination") / total
            if total
            else 0.0
        ),
        "distractor_leakage_rate": (
            sum(1 for item in noisy_items if item["distractor_leakage"]) / len(noisy_items)
            if noisy_items
            else 0.0
        ),
        "abstention_count": sum(1 for item in predictions if str(item["sql"]).strip().upper().startswith("UNANSWERABLE")),
        "format_error_rate": (
            sum(1 for item in predictions if item.get("format_error")) / total
            if total
            else 0.0
        ),
        "t0_to_t2_accuracy_drop": noise_drop,
        "per_tier": per_tier,
        "failure_breakdown": failure_breakdown,
    }
    update_run_metrics(store_path, run_id, metrics)
    return {
        "run_id": run_id,
        "model_name": getattr(client, "model", OLLAMA_MODEL),
        "run_type": run_type,
        "dataset_id": resolved_dataset_id,
        "metrics": metrics,
        "predictions": predictions,
    }
