import sqlite3
import sqlglot
from sqlglot import exp
from typing import Any


def verify_sql(sql: str, database_path) -> dict[str, Any]:
    issues = []
    if not sql or sql.upper().startswith("UNANSWERABLE"):
        return {
            "valid": False,
            "issues": [] if sql.upper().startswith("UNANSWERABLE") else ["Empty SQL response"],
            "abstained": sql.upper().startswith("UNANSWERABLE"),
        }

    try:
        expressions = sqlglot.parse(sql, read="sqlite")
        if not expressions or any(expression is None for expression in expressions):
            issues.append("SQL could not be parsed")
            return {"valid": False, "issues": issues, "abstained": False}
    except Exception as exc:
        return {"valid": False, "issues": [f"SQL parse error: {exc}"], "abstained": False}

    expression = expressions[0]
    if not isinstance(expression, exp.Select):
        issues.append("Only SELECT queries are permitted")

    referenced_tables = {table.name for table in expression.find_all(exp.Table)}
    referenced_columns = {column.name for column in expression.find_all(exp.Column)}

    with sqlite3.connect(database_path) as connection:
        table_names = {
            row[0] for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        valid_columns = set()
        for table_name in table_names:
            rows = connection.execute(f'PRAGMA table_info("{table_name}")')
            valid_columns.update(row[1] for row in rows)

    for table in referenced_tables:
        if table not in table_names:
            issues.append(f"Unknown table: {table}")

    for column in referenced_columns:
        if "." not in sql and column not in valid_columns:
            issues.append(f"Unknown column: {column}")

    execution = None
    if not issues:
        try:
            with sqlite3.connect(f"file:{database_path}?mode=ro", uri=True) as connection:
                cursor = connection.execute(sql)
                rows = [dict(zip([d[0] for d in cursor.description], row)) for row in cursor.fetchall()[:100]]
                execution = {"columns": [d[0] for d in cursor.description], "rows": rows}
        except Exception as exc:
            issues.append(f"Execution error: {exc}")

    return {"valid": not issues, "issues": issues, "abstained": False, "execution": execution}
