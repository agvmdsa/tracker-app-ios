"""Frozen static D1 acquisition adapter. ZIP contents are data, never executable.

Transformations/forest match the audited evaluation; walking and Android are excluded.
The public reference contains digests and protocol only; source identities stay private.
"""

import hashlib
import io
import json
import stat
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

import numpy as np
import pandas as pd

REFERENCE = json.loads(
    (Path(__file__).resolve().parents[1] / "assets/training_reference.json").read_text()
)
P = REFERENCE
BEACONS = P["features"]


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def numeric_digest(frame, columns):
    return digest(frame[columns].to_numpy(dtype="<f8").tobytes())


def manifest_bytes(entries):
    return json.dumps(
        {"archive_sha256": P["archive_sha256"], "recordings": entries},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


def selected_members(archive):
    """Check the exact approved source before opening ZIP; validate all names first."""
    raw = Path(archive).read_bytes()
    if digest(raw) != P["archive_sha256"]:
        raise ValueError(
            "SHA-256 differs from approved D1 acquisition; no override is supported"
        )
    with zipfile.ZipFile(io.BytesIO(raw)) as zipped:
        infos = zipped.infolist()
        names = [info.filename for info in infos]
        if (
            len(names) != len(set(names))
            or sum(i.file_size for i in infos) > 64_000_000
        ):
            raise ValueError("Repeated ZIP members or oversized acquisition")
        for info in infos:
            path = PurePosixPath(info.filename.replace("\\", "/"))
            if (
                not path.parts
                or path.is_absolute()
                or ".." in path.parts
                or any(":" in part for part in path.parts)
                or stat.S_ISLNK(info.external_attr >> 16)
                or info.flag_bits & 1
                or info.file_size > 16_000_000
            ):
                raise ValueError("Unsafe ZIP member")
        selected = []
        for name in sorted(names):
            # Four explicit static D1 phases; no walking, rejected phases or Android.
            if not name.endswith(".csv") or not any(
                f"/01-dados/{phase}/" in name
                for phase in [
                    "2026-11-25_D1-horario",
                    "2026-11-25_D1-teste",
                    "2026-11-26_D1-anti",
                    "2026-11-26_D1-miolo",
                ]
            ):
                continue
            csv = zipped.read(name)
            metadata = zipped.read(name[:-4] + ".json")
            meta = json.loads(metadata)
            if (
                meta["session"] not in P["fixed_split"]["sessions"]
                or meta["platform"] != "iOS"
            ):
                raise ValueError("Acquisition is outside the frozen static D1 protocol")
            selected.append((Path(name).stem, name, csv, metadata))
    selected.sort(key=lambda record: record[0])
    if len(selected) != 67:
        raise ValueError("Expected exactly 67 confirmed static D1 CSV/JSON pairs")
    return selected


def bootstrap(archive, destination):
    """Publish only selected private CSV/JSON pairs in a dedicated local directory."""
    selected = selected_members(archive)
    destination = Path(destination).resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    entries = []
    for rid, member, csv, metadata in selected:
        entries.append(
            {
                "recording": rid,
                "source_member": member,
                "csv": digest(csv) + ".csv",
                "csv_sha256": digest(csv),
                "metadata": digest(metadata) + ".json",
                "metadata_sha256": digest(metadata),
            }
        )
    content = manifest_bytes(entries)
    if digest(content) != P["selected_manifest_sha256"]:
        raise ValueError("Selected acquisition differs from the frozen manifest")
    if destination.exists():
        load(destination)
        return {
            "recordings": len(entries),
            "manifest_sha256": digest(content),
            "reused": True,
        }
    with tempfile.TemporaryDirectory(
        prefix=".acquisition-", dir=destination.parent
    ) as temporary:
        stage = Path(temporary)
        for entry, (_, _, csv, metadata) in zip(entries, selected):
            (stage / entry["csv"]).write_bytes(csv)
            (stage / entry["metadata"]).write_bytes(metadata)
        (stage / "manifest.json").write_bytes(content)
        load(stage)
        try:
            stage.rename(destination)
        except OSError:
            if not destination.is_dir():
                raise
            load(destination)
    return {
        "recordings": len(entries),
        "manifest_sha256": digest(content),
        "reused": False,
    }


def folds(frame):
    groups = np.array(sorted(frame.recording.unique()))
    np.random.default_rng(P["seed"]).shuffle(groups)
    mapping = {group: i % 5 for i, group in enumerate(groups)}
    return frame.recording.map(mapping).to_numpy()


def arrays(frame):
    return frame[BEACONS].to_numpy(float), frame[["x", "y"]].to_numpy(float)


def load(acquisition):
    acquisition = Path(acquisition).resolve()
    if not (acquisition / "manifest.json").is_file():
        raise ValueError(
            "D1 input missing: run tools/bootstrap_training.py --archive <approved.zip> --out <private-directory>"
        )
    manifest = (acquisition / "manifest.json").read_bytes()
    if digest(manifest) != P["selected_manifest_sha256"]:
        raise ValueError(
            "Private acquisition manifest hash differs from approved selection"
        )
    entries = json.loads(manifest)["recordings"]
    expected_files = {"manifest.json"} | {
        entry[key] for entry in entries for key in ["csv", "metadata"]
    }
    if {file.name for file in acquisition.iterdir()} != expected_files:
        raise ValueError(
            "Acquisition must contain only the selected D1 pairs and manifest"
        )
    fixed, inventory = [], []
    for entry in entries:
        payloads = {}
        for key in ["csv", "metadata"]:
            filename = entry[key]
            if Path(filename).name != filename:
                raise ValueError("Invalid acquisition member path")
            raw = (acquisition / filename).read_bytes()
            if digest(raw) != entry[key + "_sha256"]:
                raise ValueError("Private acquisition member hash mismatch")
            payloads[key] = raw
        meta = json.loads(payloads["metadata"])
        identity = json.dumps(
            [meta["platform"], meta["model"], meta["node"]], separators=(",", ":")
        ).encode()
        if digest(identity) != P["identity_sha256"]:
            raise ValueError(
                "D1 reference device differs; a new device needs a separate evaluation"
            )
        data = pd.read_csv(
            io.BytesIO(payloads["csv"]),
            dtype={key: str for key in ["beacon", "node", "model", "session", "point"]},
        )
        if (
            set(data.session) != {meta["session"]}
            or set(data.model) != {meta["model"]}
            or set(data.node) != {meta["node"]}
            or not data.beacon.isin(BEACONS).all()
            or not data.rssi.between(-127, -1).all()
            or not data.t_ms.between(meta["started_t_ms"], meta["ended_t_ms"]).all()
            or len(data[["x", "y"]].drop_duplicates()) != 1
            or not np.array_equal(data[["x", "y"]].iloc[0], [meta["x"], meta["y"]])
        ):
            raise ValueError("D1 CSV/metadata contract mismatch")
        layout = {
            beacon["id"]: [beacon["x"], beacon["y"]] for beacon in meta["beacons"]
        }
        if not np.array_equal(
            [layout[beacon] for beacon in BEACONS],
            [[2.5, 2.5], [2.5, -2.5], [-2.5, 2.5], [-2.5, -2.5]],
        ):
            raise ValueError("Beacon reference plane changed")
        duplicates, raw_count = int(data.duplicated().sum()), len(data)
        data = data.drop_duplicates()
        x, y = float(meta["x"]), float(meta["y"])
        corrected = meta["session"] == "D1-miolo" and meta["point"].upper() == "P19"
        if corrected:
            if (x, y) != (-1, -1):
                raise ValueError(
                    "P19 source differs from the collector's documented correction"
                )
            y = 1.0
        rid = entry["recording"]
        bins = ((data.t_ms - meta["started_t_ms"]) // P["window_ms"]).astype(int)
        for index, chunk in data.groupby(bins, sort=True):
            medians = chunk.groupby("beacon").rssi.median()
            if len(medians) >= P["min_beacons"]:
                fixed.append(
                    {
                        "recording": rid,
                        "session": meta["session"],
                        "date": rid[:8],
                        "bin": int(index),
                        "t_end_ms": int(
                            meta["started_t_ms"] + (index + 1) * P["window_ms"]
                        ),
                        "n_beacons": len(medians),
                        "x": x,
                        "y": y,
                        **{
                            beacon: float(medians.get(beacon, P["missing_rssi"]))
                            for beacon in BEACONS
                        },
                    }
                )
        inventory.append(
            {
                **entry,
                "session": meta["session"],
                "date": rid[:8],
                "platform": meta["platform"],
                "rows_raw": raw_count,
                "duplicates_exact": duplicates,
                "corrected_y": corrected,
                "x": x,
                "y": y,
            }
        )
    fixed = pd.DataFrame(fixed)
    if numeric_digest(fixed, P["numeric_columns"]) != P["features_numeric_sha256"]:
        raise ValueError("Derived static D1 features differ from the audited benchmark")
    return fixed, pd.DataFrame(inventory)


def make_forest(params):
    from sklearn.ensemble import RandomForestRegressor

    return RandomForestRegressor(
        n_estimators=params["trees"],
        max_depth=params["depth"],
        min_samples_leaf=params["leaf"],
        max_features=2,
        bootstrap=True,
        random_state=P["seed"],
        n_jobs=1,
    )


def fit(train):
    """Fixed CV-selected forest, no tuning or publication of a new serving model."""
    return make_forest(P["random_forest_params"]).fit(*arrays(train))
