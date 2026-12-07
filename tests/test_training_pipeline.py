from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
import zipfile

from backend.database.sample_database import create_sample_database
from backend.datasets.bird_loader import ensure_bird_databases_extracted, find_database_file
from training.common import (
    extract_gold_schema_links,
    extract_select_schema_links,
    format_target_response,
    tokenize_with_assistant_mask,
)
from training.prepare_training_data import build_training_examples


class _DummyTokenizer:
    def __call__(self, text: str, add_special_tokens: bool = False, truncation: bool = False, max_length: int = 1024):
        tokens = [abs(hash(tok)) % 10000 + 1 for tok in text.split()]
        if truncation and len(tokens) > max_length:
            tokens = tokens[:max_length]
        return {"input_ids": tokens, "attention_mask": [1] * len(tokens)}


class TrainingPipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_extract_gold_schema_links_resolves_aliases(self):
        db_path = self.root / "shop.sqlite"
        create_sample_database(db_path)
        from backend.database.manager import DatabaseManager

        tables = DatabaseManager(db_path).inspect()["tables"]
        rel_tables, links = extract_gold_schema_links(
            "SELECT c.name, SUM(p.amount) AS paid FROM customers c "
            "JOIN orders o ON c.customer_id = o.customer_id "
            "JOIN payments p ON o.order_id = p.order_id GROUP BY c.customer_id",
            tables,
        )
        self.assertEqual(rel_tables, {"customers", "orders", "payments"})
        self.assertIn("customers.name", links)
        self.assertIn("payments.amount", links)
        self.assertIn("orders.customer_id", links)

    def test_extract_select_schema_links_ignores_where_only_columns(self):
        db_path = self.root / "shop2.sqlite"
        create_sample_database(db_path)
        from backend.database.manager import DatabaseManager

        tables = DatabaseManager(db_path).inspect()["tables"]
        select_links = extract_select_schema_links(
            "SELECT c.name, SUM(p.amount) AS paid FROM customers c "
            "JOIN orders o ON c.customer_id = o.customer_id "
            "JOIN payments p ON o.order_id = p.order_id "
            "WHERE c.country = 'India' GROUP BY c.customer_id",
            tables,
        )
        self.assertEqual(select_links, ["customers.name", "payments.amount"])

    def test_tokenize_with_assistant_mask_masks_prompt_only(self):
        tok = _DummyTokenizer()
        prompt_text = "user question schema context"
        target_text = format_target_response("customers.name", "SELECT name FROM customers")
        full_text = f"{prompt_text} {target_text}"
        encoded = tokenize_with_assistant_mask(tok, prompt_text, full_text, max_seq_len=128)
        self.assertIsNotNone(encoded)
        prompt_len = len(prompt_text.split())
        self.assertEqual(encoded["labels"][:prompt_len], [-100] * prompt_len)
        self.assertTrue(all(x != -100 for x in encoded["labels"][prompt_len:]))

        # If prompt alone exceeds max_seq_len, returns None instead of training on empty target
        skipped = tokenize_with_assistant_mask(tok, prompt_text, full_text, max_seq_len=2)
        self.assertIsNone(skipped)

    def test_build_training_examples_db_isolation_and_tiers(self):
        bird_root = self.root / "bird"
        for db_name in ("db_alpha", "db_beta", "db_leaky_minidev"):
            db_dir = bird_root / "databases" / db_name
            db_dir.mkdir(parents=True, exist_ok=True)
            create_sample_database(db_dir / f"{db_name}.sqlite")

        records = []
        for i in range(12):
            records.append({
                "db_id": "db_alpha" if i < 8 else "db_beta",
                "question": f"Show customer names and countries #{i}.",
                "evidence": "Use customers table",
                "SQL": "SELECT name, country FROM customers",
            })
        # Should be excluded because it is in excluded_dbs (e.g. mini_dev)
        records.append({
            "db_id": "db_leaky_minidev",
            "question": "Leaky question",
            "SQL": "SELECT name FROM customers",
        })

        train_items, val_items, metadata = build_training_examples(
            records,
            bird_root,
            val_db_ratio=0.5,
            t3_ratio=0.25,
            max_examples=0,
            seed=42,
            excluded_dbs={"db_leaky_minidev"},
        )
        train_dbs = {x["db_id"] for x in train_items}
        val_dbs = {x["db_id"] for x in val_items}
        self.assertTrue(train_dbs.isdisjoint(val_dbs))
        self.assertNotIn("db_leaky_minidev", train_dbs | val_dbs)
        self.assertEqual(len(train_items) + len(val_items), 12)
        self.assertIn("T3", metadata["train"]["tiers"])

    def test_nested_bird_zip_extraction_and_macosx_skip(self):
        bird_root = self.root / "bird"
        db_dir = bird_root / "databases"
        db_dir.mkdir(parents=True, exist_ok=True)

        # Build sample sqlite
        sample_db = self.root / "movie_platform.sqlite"
        create_sample_database(sample_db)

        # Create inner train_databases.zip containing real sqlite + __MACOSX garbage
        inner_zip = self.root / "train_databases.zip"
        with zipfile.ZipFile(inner_zip, "w") as zf:
            zf.write(sample_db, "train_databases/movie_platform/movie_platform.sqlite")
            zf.writestr("__MACOSX/train_databases/movie_platform/._movie_platform.sqlite", b"appledouble")

        # Create outer train.zip containing nested train_databases.zip
        outer_zip = db_dir / "train.zip"
        with zipfile.ZipFile(outer_zip, "w") as zf:
            zf.write(inner_zip, "train/train_databases.zip")

        count = ensure_bird_databases_extracted(bird_root)
        self.assertEqual(count, 1)
        found = find_database_file(bird_root, "movie_platform")
        self.assertIsNotNone(found)
        self.assertFalse(found.name.startswith("._"))


if __name__ == "__main__":
    unittest.main()
