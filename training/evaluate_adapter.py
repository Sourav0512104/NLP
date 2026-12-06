import argparse
import json
from pathlib import Path
import sys
import time
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import BASE_MODEL_ID, CUSTOM_DB
from backend.datasets.bird_loader import find_database_file
from backend.evaluation.benchmark_runner import (
    classify_failure,
    compare_execution_results,
    extract_schema_link_tables,
)
from backend.inference.output_parser import parse_model_output
from backend.verification.sql_verifier import verify_sql
from training.common import format_chat_texts


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate a LoRA adapter on held-out JSONL before merging.")
    parser.add_argument("--base-model", default=BASE_MODEL_ID)
    parser.add_argument("--adapter-dir", type=Path, required=True)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--database", type=Path, default=CUSTOM_DB)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-new-tokens", type=int, default=512)
    parser.add_argument("--load-in-4bit", action="store_true")
    args = parser.parse_args()

    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig

    tokenizer = AutoTokenizer.from_pretrained(args.base_model, trust_remote_code=False)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token

    load_kwargs: dict[str, Any] = {"device_map": "auto"}
    if args.load_in_4bit and torch.cuda.is_available():
        load_kwargs["quantization_config"] = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.float16,
            bnb_4bit_use_double_quant=True,
        )
    elif torch.cuda.is_available():
        load_kwargs["torch_dtype"] = torch.float16
    else:
        load_kwargs["torch_dtype"] = torch.float32

    base_model = AutoModelForCausalLM.from_pretrained(args.base_model, **load_kwargs)
    model = PeftModel.from_pretrained(base_model, str(args.adapter_dir))
    model.eval()

    examples = [json.loads(line) for line in args.dataset.read_text(encoding="utf-8").splitlines() if line.strip()]
    bird_root = ROOT / "data" / "raw" / "bird"
    args.output.parent.mkdir(parents=True, exist_ok=True)

    predictions = []
    for example in examples:
        db_path = args.database
        if example.get("db_id"):
            found = find_database_file(bird_root, example["db_id"])
            if found is not None:
                db_path = found

        prompt_text, _ = format_chat_texts(
            tokenizer,
            example["question"],
            example["supplied_schema"],
            evidence=example.get("evidence"),
            target=None,
        )
        inputs = tokenizer(prompt_text, return_tensors="pt", add_special_tokens=False).to(model.device)
        prompt_tokens = inputs["input_ids"].shape[1]

        started = time.perf_counter()
        with torch.no_grad():
            generated = model.generate(
                **inputs,
                max_new_tokens=args.max_new_tokens,
                do_sample=False,
                pad_token_id=tokenizer.pad_token_id,
                eos_token_id=tokenizer.eos_token_id,
            )
        latency_ms = round((time.perf_counter() - started) * 1000, 1)

        raw_response = tokenizer.decode(generated[0][prompt_tokens:], skip_special_tokens=True).strip()
        parsed = parse_model_output(raw_response)
        verifier = verify_sql(parsed["sql"], db_path, supplied_schema=example["supplied_schema"])

        unanswerable = bool(
            example.get("unanswerable")
            or str(example.get("reference_sql", "")).strip().upper().startswith("UNANSWERABLE")
        )
        abstained = str(parsed["sql"]).strip().upper().startswith("UNANSWERABLE")

        if unanswerable:
            execution_correct = abstained
            match_detail = "correct_abstention" if abstained else "missed_abstention"
        else:
            comp = compare_execution_results(verifier.get("execution"), example["reference_sql"], db_path)
            execution_correct = comp["execution_correct"]
            match_detail = comp["match_detail"]
            if verifier.get("context_issues"):
                execution_correct = False
                match_detail = "outside_supplied_schema"

        failure_category = classify_failure(parsed["sql"], unanswerable, verifier, execution_correct)
        distractor_set = {t.lower() for t in example.get("distractor_tables", [])}
        leaked = sorted(
            ({t.lower() for t in verifier.get("referenced_tables", [])} | extract_schema_link_tables(parsed["schema_link"]))
            & distractor_set
        )

        predictions.append({
            "id": example["id"],
            "tier": example["tier"],
            "question": example["question"],
            "prompt": prompt_text,
            "raw_response": raw_response,
            "schema_link": parsed["schema_link"],
            "sql": parsed["sql"],
            "format_error": parsed["format_error"],
            "reference_sql": example["reference_sql"],
            "execution_correct": execution_correct,
            "match_detail": match_detail,
            "failure_category": failure_category,
            "distractor_leakage": bool(leaked),
            "leaked_distractors": leaked,
            "latency_ms": latency_ms,
        })

    args.output.write_text("\n".join(json.dumps(p) for p in predictions) + "\n", encoding="utf-8")

    per_tier = {}
    for tier in ("T0", "T1", "T2", "T3"):
        subset = [p for p in predictions if p["tier"] == tier]
        if subset:
            per_tier[tier] = {
                "count": len(subset),
                "execution_accuracy": sum(1 for p in subset if p["execution_correct"] is True) / len(subset),
            }

    summary = {
        "example_count": len(predictions),
        "execution_accuracy": sum(1 for p in predictions if p["execution_correct"] is True) / len(predictions) if predictions else 0.0,
        "per_tier": per_tier,
    }
    summary_path = args.output.with_suffix(".summary.json")
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"Wrote predictions to {args.output}")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
