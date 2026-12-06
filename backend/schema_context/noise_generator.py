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
    if tier == "T3" and remove_field:
        table_name, column_name = remove_field.split(".", 1)
        for table in selected:
            if table["name"] == table_name:
                table = dict(table)
                table["columns"] = [c for c in table["columns"] if c["name"] != column_name]
                selected[selected.index(next(x for x in selected if x["name"] == table_name))] = table
                removed_field = remove_field
                break

    return {
        "tier": tier,
        "tables": selected,
        "added_distractors": [
            table["name"] for table in selected
            if table["name"] not in relevant_table_names
        ],
        "removed_field": removed_field,
    }
