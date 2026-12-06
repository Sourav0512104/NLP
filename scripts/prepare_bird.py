import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from backend.datasets.bird_loader import (
    inspect_bird_files,
    extract_bird_archive,
    download_bird_split,
    download_bird_database_archive,
)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--archive", type=Path, help="Path to a downloaded BIRD archive")
    parser.add_argument("--archive-name", choices=["mini_dev", "dev", "train"], help="Download an official BIRD database archive")
    parser.add_argument("--split", action="append", choices=["mini_dev_sqlite", "mini_dev_mysql", "mini_dev_pg", "train_filtered"], help="Download live Hugging Face split")
    parser.add_argument("--root", type=Path, default=Path("data/raw/bird"))
    parser.add_argument("--download", action="store_true", help="Print an explicit Hugging Face download command")
    args = parser.parse_args()

    args.root.mkdir(parents=True, exist_ok=True)

    if args.download:
        print("Downloading official BIRD metadata from Hugging Face...")
        for split in ("mini_dev_sqlite", "train_filtered"):
            result = download_bird_split(args.root / "metadata", split)
            print(f"Downloaded {split}: {result}")
        print("Download the matching databases:")
        print("  python scripts/prepare_bird.py --archive-name mini_dev")
        print("  python scripts/prepare_bird.py --archive-name dev")
        print("  python scripts/prepare_bird.py --archive-name train")
        return

    if args.split:
        for split in args.split:
            result = download_bird_split(args.root / "metadata", split)
            print(f"Downloaded {split}: {result}")

    if args.archive_name:
        result = download_bird_database_archive(args.root / "databases", args.archive_name)
        print(f"Downloaded and extracted {args.archive_name}: {result}")

    if args.archive:
        inspect_bird_files(extract_bird_archive(args.archive, args.root))
    print(inspect_bird_files(args.root))


if __name__ == "__main__":
    main()
