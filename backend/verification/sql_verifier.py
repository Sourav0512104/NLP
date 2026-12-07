from contextlib import closing
import re
import sqlite3
from typing import Any

import sqlglot
from sqlglot import exp


_TABLE_LINE = re.compile(r"^\s*Table\s+([A-Za-z_][\w$]*)\s*\((.*)\)\s*$")


def parse_supplied_schema(supplied_schema: str | None) -> dict[str, set[str]]:
    """Parse serialized schema text into a mapping of lowercase table -> set of lowercase columns."""
    if not supplied_schema:
        return {}
    tables: dict[str, set[str]] = {}
    for line in supplied_schema.splitlines():
        match = _TABLE_LINE.match(line)
        if not match:
            continue
        table_name = match.group(1).lower()
        cols_raw = match.group(2)
        col_names: set[str] = set()
        for part in cols_raw.split(","):
            tokens = part.strip().split()
            if tokens:
                col_names.add(tokens[0].strip('"').lower())
        tables[table_name] = col_names
    return tables


def _extract_schema_references(expression: exp.Expression) -> tuple[set[str], dict[str, str], list[tuple[str | None, str]], set[str]]:
    """Extract real referenced tables, alias map, (table_or_alias, column) pairs, and SELECT aliases."""
    cte_names = {cte.alias_or_name.lower() for cte in expression.find_all(exp.CTE) if cte.alias_or_name}
    select_aliases = {alias.alias.lower() for alias in expression.find_all(exp.Alias) if alias.alias}

    referenced_tables: set[str] = set()
    alias_to_table: dict[str, str] = {}
    for table in expression.find_all(exp.Table):
        if not table.name:
            continue
        table_lower = table.name.lower()
        if table_lower in cte_names:
            continue
        referenced_tables.add(table_lower)
        alias_to_table[table_lower] = table_lower
        if table.alias:
            alias_to_table[table.alias.lower()] = table_lower

    column_refs: list[tuple[str | None, str]] = []
    for column in expression.find_all(exp.Column):
        if isinstance(column.this, exp.Star) or not column.name:
            continue
        qualifier = column.table.lower() if column.table else None
        column_refs.append((qualifier, column.name.lower()))

    return referenced_tables, alias_to_table, column_refs, select_aliases


def verify_sql(
    sql: str,
    database_path,
    supplied_schema: str | None = None,
    max_rows: int = 500,
) -> dict[str, Any]:
    """Validate SQL syntax, database/supplied-schema grounding, and read-only execution."""
    issues: list[str] = []
    context_issues: list[str] = []
    abstained = bool(sql and sql.strip().upper().startswith("UNANSWERABLE"))
    if not sql or abstained:
        return {
            "valid": False,
            "issues": [] if abstained else ["Empty SQL response"],
            "context_issues": [],
            "abstained": abstained,
            "referenced_tables": [],
        }

    try:
        expressions = sqlglot.parse(sql, read="sqlite")
        if not expressions or any(expression is None for expression in expressions):
            issues.append("SQL could not be parsed")
            return {"valid": False, "issues": issues, "context_issues": [], "abstained": False, "referenced_tables": []}
    except Exception as exc:
        return {
            "valid": False,
            "issues": [f"SQL parse error: {exc}"],
            "context_issues": [],
            "abstained": False,
            "referenced_tables": [],
        }

    expression = expressions[0]
    if not isinstance(expression, exp.Select):
        issues.append("Only SELECT queries are permitted")

    referenced_tables, alias_to_table, column_refs, select_aliases = _extract_schema_references(expression)

    with closing(sqlite3.connect(database_path)) as connection:
        db_table_columns: dict[str, set[str]] = {}
        table_names = [
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        ]
        for table_name in table_names:
            rows = connection.execute(f'PRAGMA table_info("{table_name}")')
            db_table_columns[table_name.lower()] = {row[1].lower() for row in rows}

    db_all_columns = {col for cols in db_table_columns.values() for col in cols}
    referenced_db_columns = {
        col
        for table_name in referenced_tables
        for col in db_table_columns.get(table_name, set())
    } or db_all_columns

    for table in sorted(referenced_tables):
        if table not in db_table_columns:
            issues.append(f"Unknown table: {table}")

    for qualifier, col_name in column_refs:
        if qualifier:
            resolved_table = alias_to_table.get(qualifier)
            if resolved_table and resolved_table in db_table_columns:
                if col_name not in db_table_columns[resolved_table]:
                    issues.append(f"Unknown column: {qualifier}.{col_name}")
            elif qualifier not in {cte.alias_or_name.lower() for cte in expression.find_all(exp.CTE) if cte.alias_or_name}:
                if qualifier not in db_table_columns:
                    issues.append(f"Unknown table: {qualifier}")
        else:
            if col_name not in select_aliases and col_name not in referenced_db_columns:
                issues.append(f"Unknown column: {col_name}")

    db_issue_count = len(issues)

    # Context-grounded check against the supplied_schema shown to the LLM (catches T3 / RAG hallucinations).
    if supplied_schema is not None:
        supplied_tables = parse_supplied_schema(supplied_schema)
        supplied_all_columns = {col for cols in supplied_tables.values() for col in cols}
        supplied_ref_columns = {
            col
            for table_name in referenced_tables
            for col in supplied_tables.get(table_name, set())
        } or supplied_all_columns

        for table in sorted(referenced_tables):
            if table not in supplied_tables:
                msg = f"Outside supplied schema (table): {table}"
                context_issues.append(msg)
                issues.append(msg)

        for qualifier, col_name in column_refs:
            if qualifier:
                resolved_table = alias_to_table.get(qualifier)
                if resolved_table and resolved_table in supplied_tables:
                    if col_name not in supplied_tables[resolved_table]:
                        msg = f"Outside supplied schema (column): {resolved_table}.{col_name}"
                        context_issues.append(msg)
                        issues.append(msg)
            else:
                if col_name not in select_aliases and col_name not in supplied_ref_columns:
                    msg = f"Outside supplied schema (column): {col_name}"
                    context_issues.append(msg)
                    issues.append(msg)

    execution = None
    # Execute against SQLite whenever the query is valid against the DB itself (even if it violated supplied_schema)
    # so the UI can still display the real rows returned while marking context compliance as failed.
    if db_issue_count == 0:
        try:
            with closing(sqlite3.connect(f"file:{database_path}?mode=ro", uri=True)) as connection:
                cursor = connection.execute(sql)
                all_fetched = cursor.fetchmany(max_rows + 1)
                truncated = len(all_fetched) > max_rows
                trimmed = all_fetched[:max_rows]
                columns = [d[0] for d in cursor.description] if cursor.description else []
                rows = [dict(zip(columns, row)) for row in trimmed]
                execution = {
                    "columns": columns,
                    "rows": rows,
                    "row_count": len(rows),
                    "truncated": truncated,
                }
        except Exception as exc:
            issues.append(f"Execution error: {exc}")

    return {
        "valid": not issues,
        "issues": issues,
        "context_issues": context_issues,
        "abstained": False,
        "referenced_tables": sorted(referenced_tables),
        "execution": execution,
    }
