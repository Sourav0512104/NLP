import argparse
import json
from pathlib import Path
import random
import sys
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import BASE_MODEL_ID
from backend.database.manager import DatabaseManager
from backend.datasets.bird_loader import (
    download_bird_database_archive,
    download_bird_split,
    ensure_bird_databases_extracted,
    find_database_file,
    load_bird_records,
)
from backend.inference.prompt_builder import build_prompt
from backend.schema_context.noise_generator import build_context
from backend.schema_context.serializer import serialize_schema
from training.common import extract_gold_schema_links, extract_select_schema_links, format_target_response


def _load_excluded_mini_dev_dbs(bird_root: Path) -> set[str]:
    excluded: set[str] = set()
    for name in ("mini_dev_sqlite.jsonl", "dev.json"):
        for path in bird_root.rglob(name):
            try:
                if path.suffix == ".jsonl":
                    for line in path.read_text(encoding="utf-8").splitlines():
                        if line.strip():
                            db_id = json.loads(line).get("db_id")
                            if db_id:
                                excluded.add(str(db_id))
                else:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    if isinstance(data, list):
                        for item in data:
                            db_id = item.get("db_id")
                            if db_id:
                                excluded.add(str(db_id))
            except Exception:
                continue
    return excluded


def _fit_context_to_char_budget(
    tables: list[dict[str, Any]],
    relevant: set[str],
    tier: str,
    seed: int,
    question: str,
    evidence: str | None,
    target_text: str,
    max_total_chars: int,
    remove_field: str | None = None,
) -> dict[str, Any]:
    """Build context and trim excess distractor tables if needed to stay within max_seq_len budget."""
    ctx = build_context(tables, relevant, tier, seed=seed, remove_field=remove_field)
    selected = list(ctx["tables"])
    distractor_names = list(ctx["added_distractors"])

    while distractor_names:
        supplied = serialize_schema(selected)
        prompt = build_prompt(question, supplied, evidence=evidence)
        if len(prompt) + len(target_text) <= max_total_chars:
            break
        drop_name = distractor_names.pop()
        selected = [t for t in selected if t["name"] != drop_name]

    ctx["tables"] = selected
    ctx["added_distractors"] = distractor_names
    return ctx


def build_training_examples(
    records: list[dict[str, Any]],
    bird_root: Path,
    val_db_ratio: float = 0.1,
    t3_ratio: float = 0.15,
    max_examples: int = 3000,
    seed: int = 42,
    max_total_chars: int = 3200,
    excluded_dbs: set[str] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Build DB-isolated train and validation JSONL examples across T0-T3 tiers."""
    rng = random.Random(seed)
    excluded = excluded_dbs or set()

    schema_cache: dict[str, dict[str, Any] | None] = {}
    valid_records: list[tuple[int, dict[str, Any], dict[str, Any], set[str], list[str]]] = []

    for idx, rec in enumerate(records):
        db_id = rec.get("db_id")
        sql = rec.get("SQL") or rec.get("query") or rec.get("sql")
        question = (rec.get("question") or "").strip()
        if not db_id or not sql or not question or db_id in excluded:
            continue

        if db_id not in schema_cache:
            db_path = find_database_file(bird_root, db_id)
            if db_path is None:
                schema_cache[db_id] = None
            else:
                try:
                    schema_cache[db_id] = DatabaseManager(db_path).inspect()
                except Exception:
                    schema_cache[db_id] = None

        schema = schema_cache[db_id]
        if not schema or not schema.get("tables"):
            continue

        relevant_tables, gold_links = extract_gold_schema_links(sql, schema["tables"])
        if not relevant_tables or not gold_links:
            continue

        valid_records.append((idx, rec, schema, relevant_tables, gold_links))

    if not valid_records:
        raise RuntimeError(f"No valid BIRD training records matched local SQLite DBs under {bird_root}")

    rng.shuffle(valid_records)
    if max_examples > 0:
        valid_records = valid_records[:max_examples]

    unique_dbs = sorted({rec["db_id"] for _, rec, _, _, _ in valid_records})
    rng.shuffle(unique_dbs)
    val_db_count = max(1, int(round(len(unique_dbs) * val_db_ratio))) if len(unique_dbs) > 1 else 0
    val_dbs = set(unique_dbs[:val_db_count])
    train_dbs = set(unique_dbs[val_db_count:])

    train_items: list[dict[str, Any]] = []
    val_items: list[dict[str, Any]] = []

    for seq_idx, (orig_idx, rec, schema, relevant_tables, gold_links) in enumerate(valid_records, 1):
        db_id = rec["db_id"]
        question = rec["question"].strip()
        evidence = rec.get("evidence")
        gold_sql = (rec.get("SQL") or rec.get("query") or rec.get("sql")).strip()

        roll = rng.random()
        if roll < t3_ratio:
            tier = "T3"
            unanswerable = True
            select_links = extract_select_schema_links(gold_sql, schema["tables"])
            select_non_id = [lnk for lnk in select_links if not lnk.lower().endswith("id") and not lnk.lower().endswith("_id")]
            gold_non_id = [lnk for lnk in gold_links if not lnk.lower().endswith("id") and not lnk.lower().endswith("_id")]
            candidates = select_non_id or select_links or gold_non_id or gold_links
            remove_field = rng.choice(candidates)
            schema_link_str = f"UNANSWERABLE: Missing required schema field {remove_field}"
            ref_sql = "UNANSWERABLE"
            target_text = format_target_response("", "", unanswerable=True, removed_field=remove_field)
        else:
            unanswerable = False
            remove_field = None
            tier_roll = rng.random()
            if tier_roll < 0.20:
                tier = "T0"
            elif tier_roll < 0.55:
                tier = "T1"
            else:
                tier = "T2"
            schema_link_str = ", ".join(gold_links)
            ref_sql = gold_sql
            target_text = format_target_response(schema_link_str, ref_sql, unanswerable=False)

        ctx = _fit_context_to_char_budget(
            schema["tables"],
            relevant_tables,
            tier,
            seed=seed + orig_idx,
            question=question,
            evidence=evidence,
            target_text=target_text,
            max_total_chars=max_total_chars,
            remove_field=remove_field,
        )
        supplied_schema = serialize_schema(ctx["tables"])
        prompt = build_prompt(question, supplied_schema, evidence=evidence)
        if len(prompt) + len(target_text) > max_total_chars + 400:
            continue

        item = {
            "id": f"bird-train-{seq_idx:06d}",
            "db_id": db_id,
            "question": question,
            "evidence": evidence,
            "supplied_schema": supplied_schema,
            "schema_link": schema_link_str,
            "reference_sql": ref_sql,
            "tier": tier,
            "distractor_tables": ctx["added_distractors"],
            "removed_field": ctx["removed_field"],
            "unanswerable": unanswerable,
        }
        if db_id in val_dbs:
            val_items.append(item)
        else:
            train_items.append(item)

    def _summarize(items: list[dict[str, Any]]) -> dict[str, Any]:
        tiers = {t: sum(1 for x in items if x["tier"] == t) for t in ("T0", "T1", "T2", "T3")}
        t3_count = tiers["T3"]
        return {
            "count": len(items),
            "tiers": tiers,
            "t3_ratio": round(t3_count / len(items), 4) if items else 0.0,
        }

    metadata = {
        "base_model": BASE_MODEL_ID,
        "seed": seed,
        "target_t3_ratio": t3_ratio,
        "excluded_mini_dev_dbs": sorted(excluded),
        "train_db_count": len(train_dbs),
        "val_db_count": len(val_dbs),
        "train": _summarize(train_items),
        "validation": _summarize(val_items),
    }
    return train_items, val_items, metadata


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare T0-T3 QLoRA training data from BIRD train_filtered.")
    parser.add_argument("--bird-root", type=Path, default=Path("data/raw/bird"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/training"))
    parser.add_argument("--download-missing", action="store_true", help="Download BIRD train_filtered metadata and train DB archive if missing.")
    parser.add_argument("--val-db-ratio", type=float, default=0.1)
    parser.add_argument("--t3-ratio", type=float, default=0.15)
    parser.add_argument("--max-examples", type=int, default=3000, help="Max balanced examples to generate (0 = all).")
    parser.add_argument("--max-total-chars", type=int, default=3200, help="Char budget keeping prompt+target under 1024 tokens.")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    if args.download_missing:
        meta_dir = args.bird_root / "metadata"
        db_dir = args.bird_root / "databases"
        if not list(args.bird_root.rglob("train_filtered.jsonl")):
            print("Downloading BIRD train_filtered metadata...")
            download_bird_split(meta_dir, "train_filtered")
        db_count = ensure_bird_databases_extracted(args.bird_root)
        if db_count == 0:
            print("Downloading BIRD train database archive...")
            download_bird_database_archive(db_dir, "train")
            db_count = ensure_bird_databases_extracted(args.bird_root)
        print(f"Ready SQLite databases under {args.bird_root}: {db_count}")

    records = load_bird_records(args.bird_root, "train_filtered")
    excluded_dbs = _load_excluded_mini_dev_dbs(args.bird_root)
    train_items, val_items, metadata = build_training_examples(
        records,
        args.bird_root,
        val_db_ratio=args.val_db_ratio,
        t3_ratio=args.t3_ratio,
        max_examples=args.max_examples,
        seed=args.seed,
        max_total_chars=args.max_total_chars,
        excluded_dbs=excluded_dbs,
    )

    args.output_dir.mkdir(parents=True, exist_ok=True)
    train_path = args.output_dir / "train.jsonl"
    val_path = args.output_dir / "validation.jsonl"
    meta_path = args.output_dir / "dataset_metadata.json"

    train_path.write_text("\n".join(json.dumps(x) for x in train_items) + "\n", encoding="utf-8")
    val_path.write_text("\n".join(json.dumps(x) for x in val_items) + "\n", encoding="utf-8")
    meta_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    print(f"Saved {len(train_items)} train and {len(val_items)} validation examples to {args.output_dir}")
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    main()
