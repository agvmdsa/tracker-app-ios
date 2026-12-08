"""Package the authenticated evaluation inputs for private delivery."""

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ml_demo.d1_reader import bootstrap as prepare_acquisition
from tools.bootstrap_serving import bootstrap as prepare_serving


def package(archive, source_assets, output):
    output = Path(output).resolve()
    with tempfile.TemporaryDirectory(prefix="bluepoint-") as source:
        stage = Path(source)
        acquisition = prepare_acquisition(archive, stage / "acquisition")
        prepare_serving(source_assets, stage / "serving")
        members = sorted(path for path in stage.rglob("*") if path.is_file())
        with tempfile.TemporaryDirectory(
            prefix=".review-", dir=output.parent
        ) as target:
            temporary = Path(target) / "inputs.zip"
            with ZipFile(temporary, "w") as bundle:
                for member in members:
                    name = member.relative_to(stage).as_posix()
                    bundle.writestr(ZipInfo(name), member.read_bytes(), ZIP_DEFLATED)
            sha256 = hashlib.sha256(temporary.read_bytes()).hexdigest()
            temporary.replace(output)
    return {
        "output": str(output),
        "sha256": sha256,
        "members": len(members),
        "recordings": acquisition["recordings"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--source-assets", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    arguments = parser.parse_args()
    receipt = package(arguments.archive, arguments.source_assets, arguments.out)
    print(json.dumps(receipt, indent=2))
