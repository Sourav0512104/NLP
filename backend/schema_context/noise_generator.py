import random
from typing import Iterable


def build_context(
    all_tables: Iterable[dict],
    relevant_table_names: set[str],
    tier: str,
    seed: int = 42,
    remove_field: str | None = None,
) -> dict:
    rng = random.Random(seed)
    tables = list(all_tables)
    by_name = {table["name"]: table for table in tables}
    relevant = [by_name[name] for name in relevant_table_names if name in by_name]

    distractor_count = {"T0": 0, "T1": 5, "T2": 15}.get(tier, 0)
    candidates = [table for table in tables if table["name"] not in relevant_table_names]
    rng.shuffle(candidates)
    selected = relevant + candidates[:distractor_count]
    rng.shuffle(selected)

    removed_field = None
    if tier == "T3" and remove_field and "." in remove_field:
        table_name, column_name = remove_field.split(".", 1)
        target_table_lower = table_name.lower()
        target_col_lower = column_name.lower()
        updated_selected = []
        for table in selected:
            table_copy = dict(table)
            if table_copy["name"].lower() == target_table_lower:
                before_count = len(table_copy["columns"])
                table_copy["columns"] = [
                    c for c in table_copy["columns"] if c["name"].lower() != target_col_lower
                ]
                if len(table_copy["columns"]) < before_count:
                    removed_field = remove_field
            # Strip any foreign keys that expose the removed column on this or referencing tables
            table_copy["foreign_keys"] = [
                fk
                for fk in table_copy.get("foreign_keys", [])
                if not (
                    (
                        table_copy["name"].lower() == target_table_lower
                        and (fk.get("column") or "").lower() == target_col_lower
                    )
                    or (
                        (fk.get("referenced_table") or "").lower() == target_table_lower
                        and (fk.get("referenced_column") or "").lower() == target_col_lower
                    )
                )
            ]
            updated_selected.append(table_copy)
        selected = updated_selected
        if removed_field is None:
            removed_field = remove_field

    return {
        "tier": tier,
        "tables": selected,
        "added_distractors": [
            table["name"] for table in selected
            if table["name"] not in relevant_table_names
        ],
        "removed_field": removed_field,
    }
