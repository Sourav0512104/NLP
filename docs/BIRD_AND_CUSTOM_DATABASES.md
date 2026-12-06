# BIRD and Custom Database Workflow

## BIRD

Use the live Mini-Dev SQLite split and filtered training set:

- `birdsql/bird_mini_dev`
- `birdsql/bird23-train-filtered`

Download them through **Datasets** or the CLI:

```powershell
python scripts/prepare_bird.py --split mini_dev_sqlite
python scripts/prepare_bird.py --split train_filtered
python scripts/prepare_bird.py --archive-name mini_dev
```

Official SQLite database archives are downloaded separately. Map every record using its actual `db_id`; do not assume database filenames are identical to `db_id`. Load the SQLite file by mapping `db_id` to the extracted database folder before schema inspection or execution.

The `/api/datasets/bird/status` endpoint reports downloaded metadata and database files. `/api/datasets/bird/samples` reads the Mini-Dev JSONL and returns `db_id`, question, evidence, and gold SQL.

## Custom databases

Open `/databases` and create a SQLite database. Define each table through:

- table name
- column names and types
- primary key flags
- JSON row objects

The backend:

1. sanitizes identifiers
2. creates the database under `data/databases/custom`
3. inspects it through SQLite PRAGMA statements
4. makes it active for playground, verification, and benchmark requests
