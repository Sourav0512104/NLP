from contextlib import closing
import re
import sqlite3
from pathlib import Path
from typing import Iterable


def safe_identifier(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9_]", "_", value.strip())
    if not value:
        raise ValueError("Identifier cannot be empty")
    if value[0].isdigit():
        value = f"_{value}"
    return value


def create_custom_database(
    destination: Path,
    name: str,
    tables: Iterable[dict],
) -> dict:
    destination.mkdir(parents=True, exist_ok=True)
    db_name = safe_identifier(name)
    path = destination / f"{db_name}.sqlite"
    if path.exists():
        path.unlink()

    with closing(sqlite3.connect(path)) as connection:
        with connection:
            for table in tables:
                table_name = safe_identifier(table["name"])
                columns = table.get("columns", [])
                if not columns:
                    raise ValueError(f"Table {table_name} has no columns")

                column_sql = []
                primary_keys = set(table.get("primary_keys", []))
                for column in columns:
                    column_name = safe_identifier(column["name"])
                    data_type = safe_identifier(column.get("type", "TEXT")).upper()
                    allowed = {"TEXT", "INTEGER", "REAL", "BLOB", "NUMERIC"}
                    if data_type not in allowed:
                        data_type = "TEXT"
                    suffix = " PRIMARY KEY" if column["name"] in primary_keys else ""
                    column_sql.append(f'"{column_name}" {data_type}{suffix}')
                connection.execute(f'CREATE TABLE "{table_name}" ({", ".join(column_sql)})')

                rows = table.get("rows", [])
                if rows:
                    names = [safe_identifier(column["name"]) for column in columns]
                    placeholders = ", ".join("?" for _ in names)
                    quoted_names = ", ".join(f'"{name}"' for name in names)
                    connection.executemany(
                        f'INSERT INTO "{table_name}" ({quoted_names}) VALUES ({placeholders})',
                        [[row.get(column["name"]) for column in columns] for row in rows],
                    )

    return {"name": name, "id": db_name, "path": str(path)}
