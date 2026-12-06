import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.config import CUSTOM_DB
from backend.database.manager import DatabaseManager
from backend.database.sample_database import create_sample_database
from backend.schema_context.noise_generator import build_context
from backend.schema_context.serializer import serialize_schema


def main() -> None:
    create_sample_database(CUSTOM_DB)
    manager = DatabaseManager(CUSTOM_DB)
    schema = manager.inspect()

    # Core answerable questions evaluated across T0 (clean), T1 (5 distractors), and T2 (15 distractors)
    paired_questions = [
        {
            "key": "customer_country",
            "relevant": {"customers"},
            "question": "List customer names and countries.",
            "reference_sql": "SELECT name, country FROM customers;",
        },
        {
            "key": "orders_india",
            "relevant": {"customers", "orders"},
            "question": "Show the order ID, order date, and status for all orders from India.",
            "reference_sql": (
                "SELECT o.order_id, o.order_date, o.status "
                "FROM orders o JOIN customers c ON o.customer_id = c.customer_id "
                "WHERE c.country = 'India';"
            ),
        },
        {
            "key": "paid_total",
            "relevant": {"customers", "orders", "payments"},
            "question": "Which customer paid the most in total, and what is their total amount paid?",
            "reference_sql": (
                "SELECT c.name, SUM(p.amount) AS total_paid "
                "FROM customers c JOIN orders o ON c.customer_id = o.customer_id "
                "JOIN payments p ON o.order_id = p.order_id "
                "GROUP BY c.customer_id, c.name ORDER BY total_paid DESC LIMIT 1;"
            ),
        },
        {
            "key": "top_product",
            "relevant": {"products", "order_items"},
            "question": "Return each product name and the total units ordered.",
            "reference_sql": (
                "SELECT p.name, SUM(oi.quantity) AS units "
                "FROM products p JOIN order_items oi ON p.product_id = oi.product_id "
                "GROUP BY p.product_id, p.name;"
            ),
        },
        {
            "key": "warehouse_stock",
            "relevant": {"warehouses", "inventory", "products"},
            "question": "List each warehouse location and the total inventory quantity stored there.",
            "reference_sql": (
                "SELECT w.location, SUM(i.quantity) AS total_quantity "
                "FROM warehouses w JOIN inventory i ON w.warehouse_id = i.warehouse_id "
                "GROUP BY w.warehouse_id, w.location;"
            ),
        },
    ]

    unanswerable_questions = [
        {
            "key": "unanswerable_loyalty",
            "relevant": {"customers"},
            "question": "List every customer's loyalty tier.",
            "remove_field": "customers.loyalty_tier",
        },
        {
            "key": "unanswerable_email",
            "relevant": {"customers"},
            "question": "Show the email address of every customer in India.",
            "remove_field": "customers.email",
        },
        {
            "key": "unanswerable_payment_currency",
            "relevant": {"payments", "orders"},
            "question": "What currency was used for each payment?",
            "remove_field": "payments.currency",
        },
        {
            "key": "unanswerable_product_weight",
            "relevant": {"products"},
            "question": "List all products and their shipping weight in kilograms.",
            "remove_field": "products.weight_kg",
        },
        {
            "key": "unanswerable_customer_country_removed",
            "relevant": {"customers"},
            "question": "Count how many customers live in each country.",
            "remove_field": "customers.country",
        },
    ]

    output = ROOT / "data" / "evaluation" / "custom_demo.jsonl"
    output.parent.mkdir(parents=True, exist_ok=True)
    records = []
    index = 1

    for q in paired_questions:
        for tier in ("T0", "T1", "T2"):
            context = build_context(
                schema["tables"],
                q["relevant"],
                tier,
                seed=100 + index,
            )
            records.append({
                "id": f"custom-{index:03d}",
                "question_group": q["key"],
                "question": q["question"],
                "reference_sql": q["reference_sql"],
                "tier": tier,
                "relevant_tables": sorted(q["relevant"]),
                "supplied_schema": serialize_schema(context["tables"]),
                "distractor_tables": context["added_distractors"],
                "removed_field": None,
                "unanswerable": False,
            })
            index += 1

    for uq in unanswerable_questions:
        context = build_context(
            schema["tables"],
            uq["relevant"],
            "T3",
            seed=100 + index,
            remove_field=uq["remove_field"],
        )
        records.append({
            "id": f"custom-{index:03d}",
            "question_group": uq["key"],
            "question": uq["question"],
            "reference_sql": "UNANSWERABLE",
            "tier": "T3",
            "relevant_tables": sorted(uq["relevant"]),
            "supplied_schema": serialize_schema(context["tables"]),
            "distractor_tables": context["added_distractors"],
            "removed_field": uq["remove_field"],
            "unanswerable": True,
        })
        index += 1

    with output.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record) + "\n")
    print(output)


if __name__ == "__main__":
    main()
