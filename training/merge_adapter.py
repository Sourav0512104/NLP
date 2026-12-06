import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from backend.config import BASE_MODEL_ID


def main() -> None:
    parser = argparse.ArgumentParser(description="Merge a trained LoRA adapter into the FP16 base model.")
    parser.add_argument("--base-model", default=BASE_MODEL_ID)
    parser.add_argument("--adapter-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    args.output_dir.mkdir(parents=True, exist_ok=True)
    print(f"Loading base model {args.base_model} on CPU in float16...")
    base_model = AutoModelForCausalLM.from_pretrained(
        args.base_model,
        torch_dtype=torch.float16,
        device_map="cpu",
        low_cpu_mem_usage=True,
    )
    tokenizer = AutoTokenizer.from_pretrained(args.base_model, trust_remote_code=False)

    print(f"Loading LoRA adapter from {args.adapter_dir}...")
    peft_model = PeftModel.from_pretrained(base_model, str(args.adapter_dir), device_map="cpu")
    merged = peft_model.merge_and_unload()

    print(f"Saving merged FP16 model to {args.output_dir}...")
    merged.save_pretrained(args.output_dir, safe_serialization=True)
    tokenizer.save_pretrained(args.output_dir)
    print("Merge complete.")


if __name__ == "__main__":
    main()
