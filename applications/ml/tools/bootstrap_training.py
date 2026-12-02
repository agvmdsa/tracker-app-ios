"""Select private static D1 pairs from the approved archive (no attachment code)."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ml_demo.d1_reader import bootstrap


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument(
        "--out",
        type=Path,
        required=True,
        help="Private dedicated acquisition directory, preferably outside synced folders",
    )
    args = parser.parse_args()
    try:
        receipt = bootstrap(args.archive, args.out)
    except (ValueError, OSError) as error:
        parser.exit(2, f"Bootstrap D1 failed: {error}\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
