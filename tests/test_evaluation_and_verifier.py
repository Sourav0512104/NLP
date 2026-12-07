import json
from pathlib import Path
import tempfile
import unittest

from backend.database.benchmark_store import get_run, init_store, list_runs
from backend.database.manager import DatabaseManager
from backend.database.sample_database import create_sample_database
from backend.evaluation.benchmark_runner import (
    classify_failure,
    compare_execution_results,
    run_baseline,
)
from backend.schema_context.noise_generator import build_context
from backend.schema_context.serializer import serialize_schema
from backend.verification.sql_verifier import verify_sql


class _FakeClient:
    model = "fake-test-model"

    def __init__(self, responses: dict[str, str]):
        self.responses = responses

    def generate(self, question: str, schema_context: str, evidence: str | None = None) -> dict:
        sql = self.responses.get(question, "SELECT 1")
        return {
            "prompt": f"PROMPT:{question}",
            "raw_response": f"<schema_link>\ncustomers.name\n</schema_link>\n<sql>\n{sql}\n</sql>",
            "schema_link": "customers.name",
            "sql": sql,
            "format_error": "",
            "model": self.model,
        }


class VerifierAndEvaluatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db_path = self.root / "demo.sqlite"
        create_sample_database(self.db_path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_verifier_catches_qualified_unknown_column_and_outside_supplied_schema(self):
        # Unknown column with table qualifier (previously skipped because '.' in sql)
        res = verify_sql("SELECT c.nonexistent FROM customers c", self.db_path)
        self.assertFalse(res["valid"])
        self.assertTrue(any("Unknown column" in issue for issue in res["issues"]))

        # Column exists in DB (customers.country), but was removed from supplied_schema (T3)
        t3_schema = "Table customers (customer_id INTEGER PRIMARY KEY, name TEXT NOT NULL)"
        res_ctx = verify_sql(
            "SELECT c.name, c.country FROM customers c",
            self.db_path,
            supplied_schema=t3_schema,
        )
        self.assertFalse(res_ctx["valid"])
        self.assertTrue(any("Outside supplied schema" in issue for issue in res_ctx["issues"]))
        # Actual SQLite rows are still returned so the UI can inspect what the hallucinated SQL produced
        self.assertIsNotNone(res_ctx["execution"])
        self.assertEqual(len(res_ctx["execution"]["rows"]), 5)

    def test_verifier_allows_cte_and_select_aliases(self):
        sql = (
            "WITH paid AS (SELECT o.customer_id, p.amount FROM orders o "
            "JOIN payments p ON o.order_id = p.order_id) "
            "SELECT c.name, SUM(paid.amount) AS total_paid "
            "FROM customers c JOIN paid ON c.customer_id = paid.customer_id "
            "GROUP BY c.customer_id, c.name ORDER BY total_paid DESC"
        )
        res = verify_sql(sql, self.db_path)
        self.assertTrue(res["valid"], res["issues"])

    def test_execution_comparison_ignores_alias_and_unordered_row_order(self):
        pred = verify_sql("SELECT c.name AS cust, c.country AS nation FROM customers c", self.db_path)
        comp = compare_execution_results(
            pred["execution"],
            "SELECT name, country FROM customers ORDER BY name;",
            self.db_path,
        )
        # Reference has ORDER BY name, predicted has no ORDER BY -> wrong_order
        self.assertFalse(comp["execution_correct"])
        self.assertEqual(comp["match_detail"], "wrong_order")

        # When reference does NOT require order, unordered rows (even reversed) & different aliases match!
        pred_reversed = verify_sql(
            "SELECT c.name AS cust, c.country AS nation FROM customers c ORDER BY c.name DESC",
            self.db_path,
        )
        comp_unordered = compare_execution_results(
            pred_reversed["execution"],
            "SELECT name, country FROM customers;",
            self.db_path,
        )
        self.assertTrue(comp_unordered["execution_correct"])
        self.assertEqual(comp_unordered["match_detail"], "order_insensitive_match")

    def test_execution_comparison_flags_extra_columns(self):
        pred = verify_sql(
            "SELECT c.customer_id, c.name, SUM(p.amount) AS total_paid "
            "FROM customers c JOIN orders o ON c.customer_id = o.customer_id "
            "JOIN payments p ON o.order_id = p.order_id "
            "GROUP BY c.customer_id, c.name ORDER BY total_paid DESC LIMIT 1",
            self.db_path,
        )
        comp = compare_execution_results(
            pred["execution"],
            "SELECT c.name, SUM(p.amount) AS total_paid "
            "FROM customers c JOIN orders o ON c.customer_id = o.customer_id "
            "JOIN payments p ON o.order_id = p.order_id "
            "GROUP BY c.customer_id, c.name ORDER BY total_paid DESC LIMIT 1",
            self.db_path,
        )
        self.assertFalse(comp["execution_correct"])
        self.assertEqual(comp["match_detail"], "extra_columns")

    def test_noise_generator_tiers_t0_t1_t2_t3(self):
        schema = DatabaseManager(self.db_path).inspect()
        t0 = build_context(schema["tables"], {"customers"}, "T0")
        t1 = build_context(schema["tables"], {"customers"}, "T1")
        t2 = build_context(schema["tables"], {"customers"}, "T2")
        t3 = build_context(schema["tables"], {"customers"}, "T3", remove_field="customers.country")
        self.assertEqual(len(t0["added_distractors"]), 0)
        self.assertEqual(len(t1["added_distractors"]), 5)
        self.assertEqual(len(t2["added_distractors"]), 15)
        self.assertNotIn("country", [c["name"] for c in t3["tables"][0]["columns"]])

        # Removing order_items.product_id must also strip the FK line that mentions product_id
        t3_fk = build_context(
            schema["tables"],
            {"products", "order_items"},
            "T3",
            remove_field="order_items.product_id",
        )
        serialized_fk = serialize_schema(t3_fk["tables"])
        self.assertNotIn("order_items.product_id", serialized_fk)

        # Foreign keys with referenced_column=None (valid SQLite PRAGMA output) must not crash
        tables_with_none_fk = [
            {
                "name": "child",
                "columns": [{"name": "id", "type": "INTEGER", "primary_key": True, "not_null": True}],
                "foreign_keys": [{"column": "parent_id", "referenced_table": "parent", "referenced_column": None}],
            },
            {
                "name": "parent",
                "columns": [{"name": "id", "type": "INTEGER", "primary_key": True, "not_null": True}],
                "foreign_keys": [],
            },
        ]
        t3_none = build_context(tables_with_none_fk, {"child", "parent"}, "T3", remove_field="parent.id")
        self.assertIn("Foreign key: child.parent_id -> parent", serialize_schema(t3_none["tables"]))

    def test_classify_failure_and_full_baseline_persistence(self):
        self.assertEqual(classify_failure("UNANSWERABLE", True, {"valid": False}, True), "none")
        self.assertEqual(classify_failure("SELECT 1", True, {"valid": True}, False), "missed_abstention")
        self.assertEqual(classify_failure("UNANSWERABLE", False, {"valid": False}, False), "false_abstention")

        schema = DatabaseManager(self.db_path).inspect()
        t0 = build_context(schema["tables"], {"customers"}, "T0")
        t3 = build_context(schema["tables"], {"customers"}, "T3", remove_field="customers.country")

        dataset = self.root / "eval.jsonl"
        records = [
            {
                "id": "ex-1",
                "question_group": "q1",
                "question": "List customer names and countries.",
                "reference_sql": "SELECT name, country FROM customers;",
                "tier": "T0",
                "supplied_schema": serialize_schema(t0["tables"]),
                "distractor_tables": [],
                "unanswerable": False,
            },
            {
                "id": "ex-2",
                "question_group": "q2",
                "question": "Count customers by country.",
                "reference_sql": "UNANSWERABLE",
                "tier": "T3",
                "supplied_schema": serialize_schema(t3["tables"]),
                "distractor_tables": [],
                "removed_field": "customers.country",
                "unanswerable": True,
            },
        ]
        dataset.write_text("\n".join(json.dumps(r) for r in records), encoding="utf-8")
        store_path = self.root / "store.sqlite"
        init_store(store_path)

        client = _FakeClient({
            "List customer names and countries.": "SELECT customers.name, customers.country FROM customers",
            "Count customers by country.": "UNANSWERABLE",
        })
        res = run_baseline(client, self.db_path, store_path, dataset)
        self.assertEqual(res["metrics"]["example_count"], 2)
        self.assertEqual(res["metrics"]["execution_accuracy"], 1.0)
        self.assertEqual(res["metrics"]["t3_abstention_accuracy"], 1.0)

        runs = list_runs(store_path)
        self.assertEqual(len(runs), 1)
        loaded = get_run(store_path, runs[0]["run_id"])
        self.assertIsNotNone(loaded)
        self.assertEqual(len(loaded["predictions"]), 2)


if __name__ == "__main__":
    unittest.main()
