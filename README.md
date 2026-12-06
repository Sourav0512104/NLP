# RobustSQL

RobustSQL benchmarks the untuned Ollama `qwen2.5-coder:1.5b` model on text-to-SQL tasks before any fine-tuning, then supports a later baseline-versus-fine-tuned comparison.

## Start the application

```powershell
py -3.12 -m pip install -r requirements.txt
python scripts/create_custom_dataset.py

cd frontend
npm install
npm run dev
```

In a second terminal:

```powershell
py -3.12 -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open `http://localhost:3000`.

## Baseline inference with Ollama

Install Ollama, then download and start the supported baseline model:

```powershell
ollama pull qwen2.5-coder:1.5b
ollama run qwen2.5-coder:1.5b
```

Ollama serves its local API at `http://127.0.0.1:11434` by default. Keep the Ollama app/service running while using RobustSQL. Configure a non-default host or model before starting the backend:

```powershell
$env:OLLAMA_BASE_URL="http://127.0.0.1:11434"
$env:OLLAMA_MODEL="qwen2.5-coder:1.5b"
py -3.12 -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Verify Ollama independently with:

```powershell
Invoke-RestMethod http://127.0.0.1:11434/api/tags
```

The dashboard checks Ollama connectivity and whether the configured model tag is installed.

## BIRD dataset

BIRD is downloaded from official live public sources.

Open **Datasets** in the UI and download:

- Mini-Dev SQLite question/SQL metadata
- Filtered training metadata
- Mini-Dev SQLite databases

For CLI automation:

```powershell
python scripts/prepare_bird.py --split mini_dev_sqlite
python scripts/prepare_bird.py --split train_filtered
python scripts/prepare_bird.py --archive-name mini_dev
```

Official sources:

- `https://huggingface.co/datasets/birdsql/bird_mini_dev`
- `https://huggingface.co/datasets/birdsql/bird23-train-filtered`
- `https://bird-bench.oss-cn-beijing.aliyuncs.com/minidev.zip`

The dataset loader preserves `db_id`, `question`, `evidence`, and gold `SQL`.

## Custom databases

Open **Databases**, enter a database name and table definition, and provide initial rows as a JSON array. The backend creates a SQLite database and makes it the active inference database.
