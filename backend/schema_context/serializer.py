from typing import Iterable


def serialize_schema(tables: Iterable[dict]) -> str:
    lines = []
    for table in tables:
        parts = []
        for column in table["columns"]:
            suffix = ""
            if column["primary_key"]:
                suffix = " PRIMARY KEY"
            elif column["not_null"]:
                suffix = " NOT NULL"
            parts.append(f"{column['name']} {column['type']}{suffix}".strip())
        lines.append(f"Table {table['name']} ({', '.join(parts)})")
        for foreign_key in table["foreign_keys"]:
            ref_table = foreign_key.get("referenced_table") or ""
            ref_col = foreign_key.get("referenced_column")
            target = f"{ref_table}.{ref_col}" if ref_col else ref_table
            lines.append(
                f"Foreign key: {table['name']}.{foreign_key['column']} -> {target}"
            )
    return "\n".join(lines)
