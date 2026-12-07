import hashlib
import json
from pathlib import Path
import shutil
from typing import Any
import zipfile

import requests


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


def _is_ignored_archive_member(name: str) -> bool:
    parts = Path(name).parts
    return "__MACOSX" in parts or Path(name).name.startswith("._")


def _is_valid_db_file(path: Path) -> bool:
    return (
        path.is_file()
        and "__MACOSX" not in path.parts
        and not path.name.startswith("._")
        and path.suffix.lower() in {".sqlite", ".db", ".sqlite3"}
    )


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
        if path.is_file() and "__MACOSX" not in path.parts and not path.name.startswith("._"):
            files.append(str(path.relative_to(root)))
    jsonl = [path for path in files if path.endswith(".json") or path.endswith(".jsonl")]
    sqlite = [path for path in files if path.endswith(".sqlite") or path.endswith(".db") or path.endswith(".sqlite3")]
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
        candidates = [
            p for p in root.rglob(name)
            if "__MACOSX" not in p.parts and not p.name.startswith("._")
        ]
        if candidates:
            path = candidates[0]
            if path.suffix == ".jsonl":
                return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
            raise ValueError(f"Unexpected BIRD metadata shape in {path}")
    raise FileNotFoundError(f"No BIRD split metadata found under {root}")


def extract_bird_archive(
    archive: Path,
    destination: Path,
    extract_nested: bool = True,
    _seen: set[Path] | None = None,
) -> Path:
    seen = _seen if _seen is not None else set()
    resolved_archive = archive.resolve()
    if resolved_archive in seen:
        return destination
    seen.add(resolved_archive)

    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zf:
        for member in zf.infolist():
            if _is_ignored_archive_member(member.filename) or member.is_dir():
                continue
            target = (destination / member.filename).resolve()
            if not str(target).startswith(str(destination.resolve())):
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)

    if extract_nested:
        for nested in sorted(destination.rglob("*.zip")):
            if _is_ignored_archive_member(str(nested)) or nested.resolve() in seen:
                continue
            extract_bird_archive(nested, nested.parent, extract_nested=True, _seen=seen)
    return destination


def ensure_bird_databases_extracted(root: Path) -> int:
    """Extract any downloaded BIRD zip archives (including nested train_databases.zip) if needed."""
    if any(_is_valid_db_file(p) for p in root.rglob("*")):
        return sum(1 for p in root.rglob("*") if _is_valid_db_file(p))

    zips = sorted(
        p for p in root.rglob("*.zip")
        if "__MACOSX" not in p.parts and not p.name.startswith("._")
    )
    nested_zips = [z for z in zips if z.parent.name != "databases"]
    outer_zips = [z for z in zips if z.parent.name == "databases"]

    for archive_path in nested_zips:
        print(f"Extracting nested BIRD archive: {archive_path} -> {archive_path.parent}")
        extract_bird_archive(archive_path, archive_path.parent, extract_nested=True)

    if not any(_is_valid_db_file(p) for p in root.rglob("*")):
        for archive_path in outer_zips:
            target_dir = archive_path.parent / archive_path.stem
            print(f"Extracting BIRD archive: {archive_path} -> {target_dir}")
            extract_bird_archive(archive_path, target_dir, extract_nested=True)

    return sum(1 for p in root.rglob("*") if _is_valid_db_file(p))


def find_database_file(root: Path, db_id: str) -> Path | None:
    exact_names = {
        f"{db_id.lower()}.sqlite",
        f"{db_id.lower()}.db",
        f"{db_id.lower()}.sqlite3",
    }
    valid_files = [p for p in root.rglob("*") if _is_valid_db_file(p)]
    for path in valid_files:
        if path.name.lower() in exact_names:
            return path
    for path in valid_files:
        if db_id.lower() in str(path).lower():
            return path
    return None
