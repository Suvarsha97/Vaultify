"""Download the Bitext dataset and save cleaned train/test files.

Run from the backend folder:
    python -m app.data.prepare_bitext --inspect   look at the raw files first
    python -m app.data.prepare_bitext             clean and save

Outputs (git-ignored, re-creatable):
    data/raw/bitext/...                      the original download
    data/processed/bitext_train.parquet      15,000 rows for the FAISS index
    data/processed/bitext_test.parquet       held-out rows, never indexed
"""

import argparse
from pathlib import Path

import pandas as pd
from huggingface_hub import snapshot_download

from app.core.config import ROOT_DIR
from app.data.bitext import flatten_row, prepare

DATASET_ID = "bitext/Bitext-combined-banking-wealth_management-mortgage_loans"
RAW_DIR = ROOT_DIR / "data" / "raw" / "bitext"
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
READERS = {".parquet": pd.read_parquet, ".csv": pd.read_csv, ".jsonl": None, ".json": None}


def download() -> Path:
    """Download the dataset files once; later runs reuse the local copy."""
    path = snapshot_download(repo_id=DATASET_ID, repo_type="dataset", local_dir=RAW_DIR)
    return Path(path)


def data_files(root: Path) -> list[Path]:
    """The dataset files, skipping hidden folders such as the download cache (.cache)."""
    return sorted(
        path
        for path in root.rglob("*")
        if path.is_file()
        and path.suffix in READERS
        and not any(part.startswith(".") for part in path.relative_to(root).parts)
    )


def read_file(path: Path) -> pd.DataFrame:
    if path.suffix in (".jsonl", ".json"):
        return pd.read_json(path, lines=path.suffix == ".jsonl")
    return READERS[path.suffix](path)


def load_split(files: list[Path], keyword: str) -> pd.DataFrame:
    """Read every file whose name contains 'train' or 'test' and flatten its rows."""
    chosen = [f for f in files if keyword in f.name.lower()]
    if not chosen:
        names = ", ".join(f.name for f in files)
        raise SystemExit(f"No '{keyword}' file found. Files present: {names}")
    raw = pd.concat([read_file(f) for f in chosen], ignore_index=True)
    return pd.DataFrame([flatten_row(row) for row in raw.to_dict(orient="records")])


def inspect(files: list[Path]) -> None:
    print("Files downloaded:")
    for f in files:
        print(f"  {f.relative_to(RAW_DIR)}  ({f.stat().st_size / 1_000_000:.1f} MB)")
    first = next((f for f in files if "train" in f.name.lower()), files[0])
    sample = read_file(first)
    print(f"\nColumns in {first.name}: {list(sample.columns)}  ({len(sample):,} rows)")
    print("\nFirst row, flattened:")
    for key, value in flatten_row(sample.iloc[0].to_dict()).items():
        print(f"  {key:9}: {str(value)[:150]}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare the Bitext dataset.")
    parser.add_argument("--inspect", action="store_true", help="show the raw files and stop")
    args = parser.parse_args()

    print(f"Downloading {DATASET_ID} (first run only) ...")
    files = data_files(download())
    if args.inspect:
        inspect(files)
        return

    train, test, report = prepare(load_split(files, "train"), load_split(files, "test"))

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    train.to_parquet(PROCESSED_DIR / "bitext_train.parquet", index=False)
    test.to_parquet(PROCESSED_DIR / "bitext_test.parquet", index=False)

    print("\nBitext preparation complete")
    print(f"  raw rows            : {report.raw_train:,} train / {report.raw_test:,} test")
    print(f"  duplicates removed  : {report.duplicates_removed:,}")
    print(f"  test rows also in train (removed): {report.leaked_test_removed:,}")
    print(f"  final               : {report.final_train:,} train / {report.final_test:,} test")
    print(f"  train by domain     : {report.domains}")
    print("  most common placeholders filled:")
    for name, count in report.placeholders.most_common(15):
        print(f"    {count:6,}  {{{{{name}}}}}")
    print(f"\nSaved to {PROCESSED_DIR}")


if __name__ == "__main__":
    main()
