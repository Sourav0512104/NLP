import json
import zipfile
import hashlib
import requests
from pathlib import Path
from typing import Any


SOURCES = {
    "mini_dev_sqlite": {
        "url": "https://huggingface.co/datasets/birdsql/bird_mini_dev/resolve/main/data/mini_dev_sqlite.jsonl",
        "filename": "mini_dev_sqlite.jsonl",
    },
    "mini_dev_mysql": {
        "url": "https://huggingface.co/datasets/birdsql/bird_mini_dev/resolve/main/data/mini_dev_mysql.jsonl",
        "filename": "mini_dev_mysql.jsonl",
    },
    "mini_dev_pg": {
        "url": "https://huggingface.co/datasets/birdsql/bird_mini_dev/resolve/main/data/mini_dev_postgresql.jsonl",
        "filename": "mini_dev_postgresql.jsonl",
    },
    "train_filtered": {
        "url": "https://huggingface.co/datasets/birdsql/bird23-train-filtered/resolve/main/data/train-00000-of-00001.jsonl",
        "filename": "train_filtered.jsonl",
    },
}

DATABASE_ARCHIVES = {
    "mini_dev": "https://bird-bench.oss-cn-beijing.aliyuncs.com/minidev.zip",
    "dev": "https://bird-bench.oss-cn-beijing.aliyuncs.com/dev.zip",
    "train": "https://bird-bench.oss-cn-beijing.aliyuncs.com/train.zip",
}


def download_file(url: str, destination: Path, chunk_size: int = 1024 * 1024) -> dict[str, Any]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=60) as response:
        response.raise_for_status()
        digest = hashlib.sha256()
        size = 0
        with destination.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=chunk_size):
                if chunk:
                    handle.write(chunk)
                    digest.update(chunk)
                    size += len(chunk)
    return {"path": str(destination), "size_bytes": size, "sha256": digest.hexdigest()}


def download_bird_split(destination: Path, split: str) -> dict[str, Any]:
    if split not in SOURCES:
        raise ValueError(f"Unsupported BIRD split: {split}")
    source = SOURCES[split]
    return download_file(source["url"], destination / source["filename"])


def download_bird_database_archive(destination: Path, archive_name: str) -> dict[str, Any]:
    if archive_name not in DATABASE_ARCHIVES:
        raise ValueError(f"Unsupported database archive: {archive_name}")
    archive_path = destination / f"{archive_name}.zip"
    download_result = download_file(DATABASE_ARCHIVES[archive_name], archive_path)
    extract_bird_archive(archive_path, destination / archive_name)
    return download_result


def inspect_bird_files(root: Path) -> dict[str, Any]:
    files = []
    for path in sorted(root.rglob("*")):
        if path.is_file():
            files.append(str(path.relative_to(root)))
    jsonl = [path for path in files if path.endswith(".json") or path.endswith(".jsonl")]
    sqlite = [path for path in files if path.endswith(".sqlite") or path.endswith(".db")]
    return {"root": str(root), "files": files[:100], "metadata_files": jsonl[:20], "database_files": sqlite[:20]}


def load_bird_records(root: Path, split_hint: str = "dev") -> list[dict[str, Any]]:
    names = (
        f"{split_hint}.json",
        f"{split_hint}.jsonl",
        "mini_dev_sqlite.jsonl",
        "dev.json",
        "train.json",
        "train_filtered.jsonl",
    )
    for name in names:
        candidates = list(root.rglob(name))
        if candidates:
            path = candidates[0]
            if path.suffix == ".jsonl":
                return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
            raise ValueError(f"Unexpected BIRD metadata shape in {path}")
    raise FileNotFoundError(f"No BIRD split metadata found under {root}")


def extract_bird_archive(archive: Path, destination: Path) -> Path:
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zf:
        zf.extractall(destination)
    return destination


def find_database_file(root: Path, db_id: str) -> Path | None:
    exact_names = {
        f"{db_id}.sqlite",
        f"{db_id}.db",
        f"{db_id}.sqlite3",
    }
    for path in root.rglob("*"):
        if path.is_file() and path.name.lower() in {name.lower() for name in exact_names}:
            return path
    for path in root.rglob("*"):
        if path.is_file() and path.suffix.lower() in {".sqlite", ".db", ".sqlite3"}:
            if db_id.lower() in str(path).lower():
                return path
    return None
