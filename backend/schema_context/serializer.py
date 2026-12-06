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
            lines.append(
                f"Foreign key: {table['name']}.{foreign_key['column']} -> "
                f"{foreign_key['referenced_table']}.{foreign_key['referenced_column']}"
            )
    return "\n".join(lines)
