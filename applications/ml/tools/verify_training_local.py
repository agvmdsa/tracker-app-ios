"""Run prepare -> read-back -> RF consumption and retry against frozen digests."""

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dataset-id", default="d1-local-check")
    args = parser.parse_args()
    os.environ.update(
        ENABLE_TRAINING_PREP="1",
        TRAINING_INPUT_ROOT=str(args.input.resolve()),
        TRAINING_OUTPUT_ROOT=str(args.output.resolve()),
    )
    from ml_demo.training_data import describe, prepare, prove_consumable

    prepared = prepare(args.dataset_id)
    initial = prove_consumable(args.dataset_id)
    assert describe(args.dataset_id) == prepared
    assert prepare(args.dataset_id) == prepared
    retry = prove_consumable(args.dataset_id)
    assert retry == initial
    print(json.dumps(retry, indent=2))


if __name__ == "__main__":
    main()
