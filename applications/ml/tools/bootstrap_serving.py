"""Copy only the explicitly selected frozen package to ignored local storage, offline."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import tempfile
import os

ROOT = Path(__file__).resolve().parents[1]


def bootstrap(source, destination=None):
    source = Path(source).resolve()
    destination = Path(destination or ROOT / ".local/bootstrap/serving").resolve()
    reference = json.loads((ROOT / "assets/serving_reference.json").read_text())
    files = reference["files_sha256"]
    # Read and authenticate every source before creating a public destination.
    contents = {}
    for name, expected in files.items():
        relative = PurePosixPath(name)
        if relative.is_absolute() or ".." in relative.parts or "\\" in name:
            raise ValueError("Invalid selected serving path")
        try:
            data = (source / name).read_bytes()
        except FileNotFoundError as exc:
            raise RuntimeError(f"Verified serving input missing: {name}") from exc
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"Frozen serving input hash mismatch: {name}")
        contents[name] = data
    if destination.exists():
        if any(not (destination / n).is_file() or hashlib.sha256((destination / n).read_bytes()).hexdigest() != h for n, h in files.items()):
            raise ValueError("Existing serving bootstrap differs; use a new local directory")
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".serving-staging-", dir=destination.parent) as temporary:
        staging = Path(temporary) / "serving"
        staging.mkdir()
        for name, data in contents.items():
            target = staging / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        os.rename(staging, destination)
    return destination


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-assets", type=Path, required=True)
    print(bootstrap(parser.parse_args().source_assets))
