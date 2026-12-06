import re


_SQL_START = re.compile(r"(?im)^\s*(SELECT|WITH)\b")
_FIELD_REFERENCE = re.compile(r"(?<![\w$])([A-Za-z_][\w$]*)\.([A-Za-z_][\w$]*)(?![\w$])")


def _clean_block(text: str) -> str:
    text = re.sub(r"```(?:sql)?\s*", "", text, flags=re.IGNORECASE)
    return text.replace("```", "").strip()


def parse_model_output(raw: str) -> dict[str, str]:
    text = _clean_block(raw)
    schema_link = ""
    sql = ""
    errors = []

    schema_open = re.search(r"<schema_link\s*>", text, re.IGNORECASE)
    schema_close = re.search(r"</schema_link\s*>", text, re.IGNORECASE)
    sql_open = re.search(r"<sql\s*>", text, re.IGNORECASE)
    sql_close = re.search(r"</sql\s*>", text, re.IGNORECASE)

    if schema_open:
        start = schema_open.end()
        possible_ends = [
            match.start()
            for match in (schema_close, sql_open, _SQL_START.search(text))
            if match and match.start() >= start
        ]
        end = min(possible_ends) if possible_ends else len(text)
        schema_link = text[start:end].strip()
        if not schema_close:
            errors.append("Missing </schema_link> closing tag")
        if schema_link and not schema_link.upper().startswith("UNANSWERABLE"):
            links = [item.strip() for item in schema_link.split(",")]
            if not all(
                re.fullmatch(r"[A-Za-z_][\w$]*\.[A-Za-z_][\w$]*", item)
                for item in links
            ):
                references = []
                for table, column in _FIELD_REFERENCE.findall(schema_link):
                    reference = f"{table}.{column}"
                    if reference not in references:
                        references.append(reference)
                errors.append("Malformed schema_link block; expected comma-separated table.column references")
                schema_link = ", ".join(references)

    if sql_open:
        start = sql_open.end()
        end = sql_close.start() if sql_close and sql_close.start() >= start else len(text)
        sql = text[start:end].strip()
        if not sql_close:
            errors.append("Missing </sql> closing tag")
    else:
        statement = _SQL_START.search(text)
        if statement:
            sql = text[statement.start():].strip()
            if not schema_link and schema_open:
                schema_link = text[schema_open.end():statement.start()].strip()
            errors.append("Missing <sql> opening tag")
        else:
            errors.append("No SELECT or WITH SQL statement found")

    sql = _clean_block(sql)
    if sql and not re.match(r"(?is)^(SELECT|WITH)\b", sql):
        errors.append("SQL must start with SELECT or WITH")
    return {
        "schema_link": schema_link,
        "sql": sql,
        "format_error": "; ".join(errors),
    }
