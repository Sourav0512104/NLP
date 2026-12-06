from contextlib import closing
import sqlite3
from pathlib import Path
from typing import Any


class DatabaseManager:
    def __init__(self, path: Path):
        self.path = path

    def inspect(self) -> dict[str, Any]:
        with closing(sqlite3.connect(self.path)) as connection:
            connection.row_factory = sqlite3.Row
            tables = []
            table_names = [
                row["name"]
                for row in connection.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
                )
            ]
            for table in table_names:
                columns = []
                for row in connection.execute(f'PRAGMA table_info("{table}")'):
                    columns.append({
                        "name": row["name"],
                        "type": row["type"],
                        "not_null": bool(row["notnull"]),
                        "primary_key": bool(row["pk"]),
                        "default": row["dflt_value"],
                    })
                foreign_keys = []
                for row in connection.execute(f'PRAGMA foreign_key_list("{table}")'):
                    foreign_keys.append({
                        "column": row["from"],
                        "referenced_table": row["table"],
                        "referenced_column": row["to"],
                    })
                tables.append({
                    "name": table,
                    "columns": columns,
                    "foreign_keys": foreign_keys,
                })
            return {"dialect": "sqlite", "tables": tables}

    def execute_readonly(self, sql: str) -> dict[str, Any]:
        stripped = sql.strip().rstrip(";")
        if not stripped.upper().startswith("SELECT") and not stripped.upper().startswith("WITH"):
            raise ValueError("Only SELECT and WITH queries are allowed")
        with closing(sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)) as connection:
            connection.row_factory = sqlite3.Row
            cursor = connection.execute(stripped)
            rows = [dict(row) for row in cursor.fetchmany(100)]
            return {
                "columns": [description[0] for description in cursor.description or []],
                "rows": rows,
                "row_count": len(rows),
                "truncated": cursor.fetchmany(1) != [],
            }
