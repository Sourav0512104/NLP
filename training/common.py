import sys
from pathlib import Path
from typing import Any

import sqlglot
from sqlglot import exp

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.inference.prompt_builder import build_prompt


def format_target_response(
    schema_link: str,
    sql: str,
    unanswerable: bool = False,
    removed_field: str | None = None,
) -> str:
    """Format expected assistant output matching output_parser.py and training/README.md."""
    if unanswerable:
        missing = removed_field or "unknown.field"
        return (
            "<schema_link>\n"
            f"UNANSWERABLE: Missing required schema field {missing}\n"
            "</schema_link>\n"
            "<sql>\n"
            "UNANSWERABLE\n"
            "</sql>"
        )
    return (
        "<schema_link>\n"
        f"{schema_link.strip()}\n"
        "</schema_link>\n"
        "<sql>\n"
        f"{sql.strip()}\n"
        "</sql>"
    )


def build_chat_messages(
    question: str,
    supplied_schema: str,
    evidence: str | None = None,
    target: str | None = None,
) -> list[dict[str, str]]:
    """Build chat messages matching Ollama /api/chat inference format."""
    prompt = build_prompt(question, supplied_schema, evidence=evidence)
    messages = [{"role": "user", "content": prompt}]
    if target is not None:
        messages.append({"role": "assistant", "content": target})
    return messages


def format_chat_texts(
    tokenizer: Any,
    question: str,
    supplied_schema: str,
    evidence: str | None = None,
    target: str | None = None,
) -> tuple[str, str | None]:
    """Render prompt text (with generation prompt) and optional full prompt+target text."""
    prompt_messages = build_chat_messages(question, supplied_schema, evidence=evidence)
    prompt_text = tokenizer.apply_chat_template(
        prompt_messages,
        tokenize=False,
        add_generation_prompt=True,
    )
    if target is None:
        return prompt_text, None

    full_messages = build_chat_messages(question, supplied_schema, evidence=evidence, target=target)
    full_text = tokenizer.apply_chat_template(
        full_messages,
        tokenize=False,
        add_generation_prompt=False,
    )
    return prompt_text, full_text


def tokenize_with_assistant_mask(
    tokenizer: Any,
    prompt_text: str,
    full_text: str,
    max_seq_len: int = 1024,
) -> dict[str, list[int]] | None:
    """Tokenize full conversation and mask prompt tokens with -100 in labels."""
    prompt_ids = tokenizer(prompt_text, add_special_tokens=False)["input_ids"]
    full_encoded = tokenizer(
        full_text,
        add_special_tokens=False,
        truncation=True,
        max_length=max_seq_len,
    )
    input_ids = full_encoded["input_ids"]
    attention_mask = full_encoded["attention_mask"]

    prompt_len = len(prompt_ids)
    if prompt_len >= len(input_ids):
        # Entire assistant response was truncated; skip example instead of training on empty target.
        return None

    labels = ([-100] * prompt_len) + input_ids[prompt_len:]
    return {
        "input_ids": input_ids,
        "attention_mask": attention_mask,
        "labels": labels,
    }


def extract_gold_schema_links(sql: str, db_tables: list[dict[str, Any]]) -> tuple[set[str], list[str]]:
    """Extract relevant table names and ordered table.column references from a gold SQL query."""
    try:
        parsed = sqlglot.parse(sql, read="sqlite")
        if not parsed or parsed[0] is None:
            return set(), []
    except Exception:
        return set(), []

    expression = parsed[0]
    table_by_lower = {t["name"].lower(): t for t in db_tables}
    cols_by_table_lower = {
        t["name"].lower(): {c["name"].lower(): c["name"] for c in t["columns"]}
        for t in db_tables
    }
    cte_names = {cte.alias_or_name.lower() for cte in expression.find_all(exp.CTE) if cte.alias_or_name}
    select_aliases = {alias.alias.lower() for alias in expression.find_all(exp.Alias) if alias.alias}

    relevant_tables: set[str] = set()
    alias_to_table: dict[str, str] = {}
    for table in expression.find_all(exp.Table):
        if not table.name:
            continue
        t_lower = table.name.lower()
        if t_lower in cte_names or t_lower not in table_by_lower:
            continue
        canonical_name = table_by_lower[t_lower]["name"]
        relevant_tables.add(canonical_name)
        alias_to_table[t_lower] = t_lower
        if table.alias:
            alias_to_table[table.alias.lower()] = t_lower

    ordered_links: list[str] = []
    for column in expression.find_all(exp.Column):
        if isinstance(column.this, exp.Star) or not column.name:
            continue
        col_lower = column.name.lower()
        qualifier = column.table.lower() if column.table else None
        if qualifier:
            resolved = alias_to_table.get(qualifier)
            if resolved and resolved in cols_by_table_lower and col_lower in cols_by_table_lower[resolved]:
                ref = f"{table_by_lower[resolved]['name']}.{cols_by_table_lower[resolved][col_lower]}"
                if ref not in ordered_links:
                    ordered_links.append(ref)
        else:
            if col_lower in select_aliases:
                continue
            for rel_table in sorted(relevant_tables):
                rel_lower = rel_table.lower()
                if col_lower in cols_by_table_lower.get(rel_lower, {}):
                    ref = f"{rel_table}.{cols_by_table_lower[rel_lower][col_lower]}"
                    if ref not in ordered_links:
                        ordered_links.append(ref)
                    break

    return relevant_tables, ordered_links


def extract_select_schema_links(sql: str, db_tables: list[dict[str, Any]]) -> list[str]:
    """Extract table.column references that appear in the top-level SELECT projection."""
    try:
        parsed = sqlglot.parse(sql, read="sqlite")
        if not parsed or parsed[0] is None or not isinstance(parsed[0], exp.Select):
            return []
    except Exception:
        return []

    expression = parsed[0]
    table_by_lower = {t["name"].lower(): t for t in db_tables}
    cols_by_table_lower = {
        t["name"].lower(): {c["name"].lower(): c["name"] for c in t["columns"]}
        for t in db_tables
    }
    cte_names = {cte.alias_or_name.lower() for cte in expression.find_all(exp.CTE) if cte.alias_or_name}

    relevant_tables: set[str] = set()
    alias_to_table: dict[str, str] = {}
    for table in expression.find_all(exp.Table):
        if not table.name:
            continue
        t_lower = table.name.lower()
        if t_lower in cte_names or t_lower not in table_by_lower:
            continue
        relevant_tables.add(table_by_lower[t_lower]["name"])
        alias_to_table[t_lower] = t_lower
        if table.alias:
            alias_to_table[table.alias.lower()] = t_lower

    select_links: list[str] = []
    for proj in expression.expressions:
        for column in proj.find_all(exp.Column):
            if isinstance(column.this, exp.Star) or not column.name:
                continue
            col_lower = column.name.lower()
            qualifier = column.table.lower() if column.table else None
            if qualifier:
                resolved = alias_to_table.get(qualifier)
                if resolved and resolved in cols_by_table_lower and col_lower in cols_by_table_lower[resolved]:
                    ref = f"{table_by_lower[resolved]['name']}.{cols_by_table_lower[resolved][col_lower]}"
                    if ref not in select_links:
                        select_links.append(ref)
            else:
                for rel_table in sorted(relevant_tables):
                    rel_lower = rel_table.lower()
                    if col_lower in cols_by_table_lower.get(rel_lower, {}):
                        ref = f"{rel_table}.{cols_by_table_lower[rel_lower][col_lower]}"
                        if ref not in select_links:
                            select_links.append(ref)
                        break
    return select_links
