import argparse
from dataclasses import dataclass
import importlib.metadata
import json
from pathlib import Path
import platform
import random
import sys
import time
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import BASE_MODEL_ID
from training.common import (
    format_chat_texts,
    format_target_response,
    tokenize_with_assistant_mask,
)


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _collect_environment(torch_mod: Any) -> dict[str, Any]:
    packages = {}
    for pkg in ("torch", "transformers", "peft", "bitsandbytes", "accelerate", "datasets", "sqlglot"):
        try:
            packages[pkg] = importlib.metadata.version(pkg)
        except importlib.metadata.PackageNotFoundError:
            packages[pkg] = "not-installed"
    gpu_info = {}
    if torch_mod.cuda.is_available():
        gpu_info = {
            "device_count": torch_mod.cuda.device_count(),
            "device_name": torch_mod.cuda.get_device_name(0),
            "capability": ".".join(str(x) for x in torch_mod.cuda.get_device_capability(0)),
            "total_vram_mb": round(torch_mod.cuda.get_device_properties(0).total_memory / (1024 * 1024), 1),
        }
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "packages": packages,
        "cuda_available": torch_mod.cuda.is_available(),
        "gpu": gpu_info,
    }


@dataclass
class PadCollator:
    pad_token_id: int

    def __call__(self, features: list[dict[str, list[int]]]) -> dict[str, Any]:
        import torch

        max_len = max(len(f["input_ids"]) for f in features)
        batch_input_ids = []
        batch_attention = []
        batch_labels = []
        for f in features:
            pad_len = max_len - len(f["input_ids"])
            batch_input_ids.append(f["input_ids"] + [self.pad_token_id] * pad_len)
            batch_attention.append(f["attention_mask"] + [0] * pad_len)
            batch_labels.append(f["labels"] + [-100] * pad_len)

        return {
            "input_ids": torch.tensor(batch_input_ids, dtype=torch.long),
            "attention_mask": torch.tensor(batch_attention, dtype=torch.long),
            "labels": torch.tensor(batch_labels, dtype=torch.long),
        }


def _prepare_tokenized_records(
    records: list[dict[str, Any]],
    tokenizer: Any,
    max_seq_len: int,
) -> tuple[list[dict[str, list[int]]], int]:
    tokenized = []
    skipped = 0
    for rec in records:
        target = format_target_response(
            rec.get("schema_link", ""),
            rec.get("reference_sql", ""),
            unanswerable=bool(rec.get("unanswerable")),
            removed_field=rec.get("removed_field"),
        )
        prompt_text, full_text = format_chat_texts(
            tokenizer,
            rec["question"],
            rec["supplied_schema"],
            evidence=rec.get("evidence"),
            target=target,
        )
        encoded = tokenize_with_assistant_mask(tokenizer, prompt_text, full_text, max_seq_len=max_seq_len)
        if encoded is None:
            skipped += 1
            continue
        tokenized.append(encoded)
    return tokenized, skipped


def main() -> None:
    parser = argparse.ArgumentParser(description="Fine-tune Qwen2.5-Coder-1.5B-Instruct with 4-bit QLoRA.")
    parser.add_argument("--base-model", default=BASE_MODEL_ID)
    parser.add_argument("--train-file", type=Path, required=True)
    parser.add_argument("--validation-file", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--epochs", type=float, default=2.0)
    parser.add_argument("--max-steps", type=int, default=-1, help="Set e.g. 20 for a quick VRAM memory test.")
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--grad-accum", type=int, default=16)
    parser.add_argument("--lr", type=float, default=1e-4)
    parser.add_argument("--max-seq-len", type=int, default=1024)
    parser.add_argument("--lora-r", type=int, default=16)
    parser.add_argument("--lora-alpha", type=int, default=32)
    parser.add_argument("--lora-dropout", type=float, default=0.05)
    parser.add_argument("--eval-steps", type=int, default=50)
    parser.add_argument("--save-steps", type=int, default=50)
    parser.add_argument("--resume-from-checkpoint", type=str, default=None)
    parser.add_argument("--init-adapter", type=Path, default=None, help="Existing LoRA adapter directory to continue fine-tuning from.")
    args = parser.parse_args()

    import numpy as np
    import torch
    from datasets import Dataset
    from peft import LoraConfig, PeftModel, get_peft_model, prepare_model_for_kbit_training
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
        Trainer,
        TrainingArguments,
    )

    random.seed(args.seed)
    np.random.seed(args.seed)
    torch.manual_seed(args.seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(args.seed)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    env_info = _collect_environment(torch)
    (args.output_dir / "environment.json").write_text(json.dumps(env_info, indent=2), encoding="utf-8")

    tokenizer = AutoTokenizer.from_pretrained(args.base_model, trust_remote_code=False)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    tokenizer.padding_side = "right"

    train_raw = _load_jsonl(args.train_file)
    val_raw = _load_jsonl(args.validation_file)
    train_tok, skipped_train = _prepare_tokenized_records(train_raw, tokenizer, args.max_seq_len)
    val_tok, skipped_val = _prepare_tokenized_records(val_raw, tokenizer, args.max_seq_len)

    if not train_tok:
        raise RuntimeError("No training records survived tokenization within max_seq_len.")

    train_ds = Dataset.from_list(train_tok)
    val_ds = Dataset.from_list(val_tok) if val_tok else None

    bnb_config = BitsAndBytesConfig(
        load_in_4bit=True,
        bnb_4bit_quant_type="nf4",
        bnb_4bit_compute_dtype=torch.float16,
        bnb_4bit_use_double_quant=True,
    )
    model = AutoModelForCausalLM.from_pretrained(
        args.base_model,
        quantization_config=bnb_config,
        device_map="auto",
        attn_implementation="sdpa",
    )
    model.config.use_cache = False
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)

    init_adapter_path = args.init_adapter
    if init_adapter_path is not None and not (init_adapter_path / "adapter_config.json").exists():
        checkpoints = sorted(
            [p for p in init_adapter_path.glob("checkpoint-*") if (p / "adapter_config.json").exists()],
            key=lambda p: int(p.name.split("-")[-1]) if p.name.split("-")[-1].isdigit() else -1,
        )
        if checkpoints:
            init_adapter_path = checkpoints[-1]
        else:
            print(
                f"WARNING: adapter_config.json not found at {init_adapter_path}; "
                "falling back to fresh LoRA initialization."
            )
            init_adapter_path = None

    if init_adapter_path is not None:
        print(f"Initializing trainable LoRA weights from {init_adapter_path}...")
        model = PeftModel.from_pretrained(model, str(init_adapter_path), is_trainable=True)
    else:
        lora_config = LoraConfig(
            r=args.lora_r,
            lora_alpha=args.lora_alpha,
            lora_dropout=args.lora_dropout,
            bias="none",
            task_type="CAUSAL_LM",
            target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
        )
        model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()

    is_memory_test = args.max_steps > 0
    has_val = val_ds is not None and not is_memory_test
    training_args = TrainingArguments(
        output_dir=str(args.output_dir),
        num_train_epochs=args.epochs,
        max_steps=args.max_steps,
        per_device_train_batch_size=args.batch_size,
        per_device_eval_batch_size=args.batch_size,
        gradient_accumulation_steps=args.grad_accum,
        learning_rate=args.lr,
        lr_scheduler_type="cosine",
        warmup_ratio=0.05,
        optim="paged_adamw_8bit" if torch.cuda.is_available() else "adamw_torch",
        fp16=torch.cuda.is_available(),
        bf16=False,
        logging_steps=5 if is_memory_test else 10,
        eval_strategy="steps" if has_val else "no",
        eval_steps=args.eval_steps,
        save_strategy="no" if is_memory_test else "steps",
        save_steps=args.save_steps,
        save_total_limit=3,
        load_best_model_at_end=has_val,
        metric_for_best_model="eval_loss" if has_val else None,
        greater_is_better=False if has_val else None,
        gradient_checkpointing=True,
        gradient_checkpointing_kwargs={"use_reentrant": False},
        seed=args.seed,
        data_seed=args.seed,
        remove_unused_columns=False,
        report_to="none",
    )

    run_config = {
        "cli_args": {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()},
        "train_examples": len(train_tok),
        "skipped_train": skipped_train,
        "val_examples": len(val_tok),
        "skipped_val": skipped_val,
    }
    (args.output_dir / "run_config.json").write_text(json.dumps(run_config, indent=2), encoding="utf-8")

    if torch.cuda.is_available():
        torch.cuda.reset_peak_memory_stats()

    trainer = Trainer(
        model=model,
        args=training_args,
        train_dataset=train_ds,
        eval_dataset=val_ds if has_val else None,
        data_collator=PadCollator(pad_token_id=tokenizer.pad_token_id),
    )

    start_time = time.perf_counter()
    train_result = trainer.train(resume_from_checkpoint=args.resume_from_checkpoint)
    elapsed_sec = round(time.perf_counter() - start_time, 2)

    loss_payload = {
        "train_metrics": train_result.metrics,
        "elapsed_seconds": elapsed_sec,
        "log_history": trainer.state.log_history,
    }
    (args.output_dir / "loss_history.json").write_text(json.dumps(loss_payload, indent=2), encoding="utf-8")

    if torch.cuda.is_available():
        mem_stats = {
            "is_memory_test": is_memory_test,
            "max_steps": args.max_steps,
            "elapsed_seconds": elapsed_sec,
            "peak_allocated_mb": round(torch.cuda.max_memory_allocated() / (1024 * 1024), 1),
            "peak_reserved_mb": round(torch.cuda.max_memory_reserved() / (1024 * 1024), 1),
            "train_loss": train_result.metrics.get("train_loss"),
        }
        (args.output_dir / "memory_test.json").write_text(json.dumps(mem_stats, indent=2), encoding="utf-8")
        print("GPU memory stats:", json.dumps(mem_stats, indent=2))

    if not is_memory_test:
        model.save_pretrained(args.output_dir)
        tokenizer.save_pretrained(args.output_dir)
        print(f"Saved fine-tuned LoRA adapter and tokenizer to {args.output_dir}")


if __name__ == "__main__":
    main()
