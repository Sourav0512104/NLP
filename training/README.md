# Person Two Handoff: QLoRA Training and Deployment

## Before starting

The person-one baseline must remain immutable. Before training, verify:

1. `artifacts/robustsql.sqlite` contains a `baseline` benchmark run.
2. The baseline run has complete prompt, raw response, schema link, SQL, verifier report, and execution result fields.
3. `data/evaluation/custom_demo.jsonl` contains the fixed held-out custom examples.
4. The person-one UI shows BIRD status and can create/select custom databases.
5. The fine-tuning process uses only `Qwen/Qwen2.5-Coder-1.5B-Instruct`.

Do not replace or overwrite the baseline artifact.

## 1. Prepare training data

Use BIRD training records and the matching SQLite databases. Inspect actual field names; do not assume a fixed BIRD schema.

Create JSONL records with this shape:

```json
{
  "id": "bird-train-000001",
  "db_id": "actual_database_id",
  "question": "Natural-language question",
  "supplied_schema": "Visible schema text",
  "schema_link": "relevant_table.relevant_column",
  "reference_sql": "SELECT ...",
  "tier": "T1",
  "unanswerable": false
}
```

Generate T0, T1, T2, and T3 examples. Reproduce the target approximately 15% T3 ratio and record the actual ratio in experiment metadata.

Training output must use:

```text
<schema_link>
...
</schema_link>
<sql>
...
</sql>
```

For T3:

```text
<schema_link>
UNANSWERABLE: Missing required schema field table.column
</schema_link>
<sql>
UNANSWERABLE
</sql>
```

## 2. Run QLoRA

Use a T4-class cloud GPU where possible:

- rank 16
- alpha 32
- dropout 0.05
- NF4 4-bit
- gradient checkpointing
- batch size 1 or 2
- gradient accumulation 8 or 16
- learning rate 1e-4
- two epochs
- sequence length 1024
- paged AdamW 8-bit if available
- FP16 on T4
- deterministic seed 42

Before full training, run a 20-step memory test and save the result.

```powershell
python training/train_qlora.py `
  --train-file data/training/train.jsonl `
  --validation-file data/training/validation.jsonl `
  --output-dir models/adapters/robustsql-qlora `
  --seed 42
```

Save:

- adapter weights
- training loss and validation loss
- checkpoints
- model/card configuration
- full CLI arguments
- environment and package versions
- memory test output

## 3. Evaluate the adapter

Before merging, evaluate on held-out data using exactly the same prompt template and deterministic settings used by the baseline.

Do not test on training examples or on near-duplicate questions from the same source database.

```powershell
python training/evaluate_adapter.py `
  --adapter-dir models/adapters/robustsql-qlora `
  --dataset data/evaluation/custom_demo.jsonl `
  --output artifacts/finetuned/custom_demo_predictions.jsonl
```

The output must include the complete prompt and raw response for each example.

## 4. Merge and convert

Merge the adapter into exactly the same compatible base model:

```powershell
python training/merge_adapter.py `
  --base-model Qwen/Qwen2.5-Coder-1.5B-Instruct `
  --adapter-dir models/adapters/robustsql-qlora `
  --output-dir models/merged/qwen2.5-coder-1.5b-robustsql
```

Convert and quantize to GGUF using llama.cpp:

```powershell
bash training/convert_to_gguf.sh models/merged/qwen2.5-coder-1.5b-robustsql models/gguf
bash training/quantize_model.sh models/gguf/robustsql-f16.gguf models/gguf/robustsql-q4_k_m.gguf
```

Copy only the final Q4_K_M GGUF artifact to the local laptop if it remains practical. Document memory use and generation speed.

## 5. Local inference and UI wiring

Ollama is the project's local inference runtime. After exporting the merged model to GGUF, create an Ollama model using a `Modelfile`:

```text
FROM C:/path/to/robustsql-q4_k_m.gguf
PARAMETER temperature 0
```

Then register and run it:

```powershell
ollama create robustsql-finetuned -f Modelfile
ollama run robustsql-finetuned
```

The backend uses Ollama's `/api/tags` and `/api/chat` endpoints. The baseline uses `qwen2.5-coder:1.5b`; set `OLLAMA_MODEL=robustsql-finetuned` for a separate fine-tuned run. Do not overwrite the baseline model tag or its saved predictions.

Before declaring success:

- run the exact baseline cases under the exact same prompt and decoding settings
- save every fine-tuned prediction
- add a fine-tuned run to `benchmark_runs`
- report whether each metric improved, degraded, or remained unchanged
- do not hardcode or rewrite model predictions
- do not claim improvement unless the saved measurements support it

If a metric does not improve, preserve the result and add error analysis explaining the observed failures.
