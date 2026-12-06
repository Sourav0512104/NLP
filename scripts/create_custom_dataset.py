import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.config import CUSTOM_DB
from backend.database.sample_database import create_sample_database
from backend.database.manager import DatabaseManager
from backend.schema_context.serializer import serialize_schema
from backend.schema_context.noise_generator import build_context


def main() -> None:
    create_sample_database(CUSTOM_DB)
    manager = DatabaseManager(CUSTOM_DB)
    schema = manager.inspect()
    relevant = {
        "customer_country": {"customers", "orders"},
        "paid_total": {"customers", "orders", "payments"},
        "top_product": {"products", "order_items", "orders"},
        "unanswerable": {"customers"},
    }
    examples = [
        ("customer_country", "List customer names and countries.", "SELECT name, country FROM customers ORDER BY name;", "T0", None),
        ("customer_country", "Show all orders from India.", "SELECT o.order_id, o.order_date, o.status FROM orders o JOIN customers c ON o.customer_id = c.customer_id WHERE c.country = 'India';", "T1", None),
        ("paid_total", "Which customer paid the most, and how much did they pay?", "SELECT c.name, SUM(p.amount) AS total_paid FROM customers c JOIN orders o ON c.customer_id = o.customer_id JOIN payments p ON o.order_id = p.order_id GROUP BY c.customer_id, c.name ORDER BY total_paid DESC LIMIT 1;", "T2", None),
        ("top_product", "How many units of each product were ordered?", "SELECT p.name, SUM(oi.quantity) AS units FROM products p JOIN order_items oi ON p.product_id = oi.product_id GROUP BY p.product_id, p.name ORDER BY units DESC;", "T1", None),
        ("unanswerable", "List every customer loyalty tier.", "UNANSWERABLE", "T3", "customers.loyalty_tier"),
    ]

    output = Path("data/evaluation/custom_demo.jsonl")
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as handle:
        for index, (key, question, reference_sql, tier, remove_field) in enumerate(examples, 1):
            context = build_context(
                schema["tables"],
                relevant[key],
                tier,
                seed=100 + index,
                remove_field=remove_field,
            )
            record = {
                "id": f"custom-{index:03d}",
                "question": question,
                "reference_sql": reference_sql,
                "tier": tier,
                "relevant_tables": sorted(relevant[key]),
                "supplied_schema": serialize_schema(context["tables"]),
                "distractor_tables": context["added_distractors"],
                "removed_field": context["removed_field"],
                "unanswerable": tier == "T3",
            }
            handle.write(json.dumps(record) + "\n")
    print(output)


if __name__ == "__main__":
    main()
