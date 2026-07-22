"""One-time: download the raw "Loan Prediction Problem Dataset" (Analytics
Vidhya / Kaggle, altruistdelhite04/loan-prediction-problem-dataset) via
kagglehub into backend/app/data/loan_prediction_raw.csv.

Not redistributed (gitignored) — Kaggle dataset licensing is ambiguous for
redistribution in a public repo, so only the *derived* scenario text
(backend/app/scenarios/presets.py, produced by build_scenarios_from_dataset.py)
is committed. See docs/PLAN.md Section B.

Requires a free Kaggle account + API token (~/.kaggle/kaggle.json or the
KAGGLE_USERNAME/KAGGLE_KEY env vars) — see
https://github.com/Kaggle/kagglehub#authenticate.

Usage:
    python -m scripts.fetch_dataset
"""

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

DATASET_SLUG = "altruistdelhite04/loan-prediction-problem-dataset"
OUTPUT_PATH = Path(__file__).resolve().parent.parent / "app" / "data" / "loan_prediction_raw.csv"


def main() -> None:
    try:
        import kagglehub
    except ImportError:
        print(
            "kagglehub is not installed. It's a dataset-fetch-only dependency "
            "(not required to run the app) — install with: pip install kagglehub",
            file=sys.stderr,
        )
        sys.exit(1)

    print(f"Downloading {DATASET_SLUG} via kagglehub...")
    dataset_dir = Path(kagglehub.dataset_download(DATASET_SLUG))

    csv_candidates = sorted(dataset_dir.glob("*.csv"))
    if not csv_candidates:
        print(f"No CSV found in downloaded dataset at {dataset_dir}", file=sys.stderr)
        sys.exit(1)

    # The dataset ships one training CSV with the Loan_Status label column;
    # prefer a file with "train" in the name if there's more than one.
    source = next((p for p in csv_candidates if "train" in p.name.lower()), csv_candidates[0])

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(source, OUTPUT_PATH)
    print(f"Wrote {OUTPUT_PATH} ({OUTPUT_PATH.stat().st_size} bytes)")
    print("Next: python -m scripts.build_scenarios_from_dataset")


if __name__ == "__main__":
    main()
