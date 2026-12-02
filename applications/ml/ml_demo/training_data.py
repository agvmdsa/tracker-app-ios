"""Portable static D1 preparation and proof; immutable derived partitions only."""

import hashlib
import io
import json
import os
import re
import tempfile
from contextlib import contextmanager
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd

from ml_demo import d1_reader

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = d1_reader.REFERENCE
PROTOCOL = REFERENCE
FEATURES = REFERENCE["features"]
DATES = PROTOCOL["fixed_split"]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dataset_path(root, identifier):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", identifier):
        raise ValueError(
            "Dataset ID must be a safe local name of at most 80 characters"
        )
    root = Path(root).resolve()
    target = (root / identifier).resolve()
    if target.parent != root:
        raise ValueError("Dataset must stay inside the configured output directory")
    return target


def settings():
    if os.environ.get("ENABLE_TRAINING_PREP") != "1":
        raise RuntimeError(
            "Training preparation is disabled; use the local read-only training override"
        )
    return (
        Path(
            os.environ.get("TRAINING_INPUT_ROOT", ROOT / ".local/bootstrap/acquisition")
        ).resolve(),
        Path(
            os.environ.get("TRAINING_OUTPUT_ROOT", ROOT / ".local/training-data")
        ).resolve(),
    )


def shared_reader():
    acquisition, output = settings()
    if not acquisition.is_dir():
        raise ValueError(
            "Private D1 input missing; run tools/bootstrap_training.py first"
        )
    return d1_reader, acquisition, output


def validate_split(train, holdout, reader=None):
    for frame, date in [(train, DATES["train_date"]), (holdout, DATES["test_date"])]:
        required = {
            "recording",
            "session",
            "date",
            "bin",
            "analysis_row",
            "x",
            "y",
            "n_beacons",
            *FEATURES,
        }
        if not required.issubset(frame.columns) or frame.empty:
            raise ValueError(
                "Missing D1 columns or empty dataset; beacon names are strings"
            )
        if set(frame.date.astype(str)) != {date} or not set(frame.session).issubset(
            DATES["sessions"]
        ):
            raise ValueError("Non-D1 date/protocol in dataset")
        if (
            frame.duplicated(["recording", "bin"]).any()
            or frame.analysis_row.duplicated().any()
        ):
            raise ValueError("Repeated window key or original order")
        values = frame[FEATURES + ["x", "y"]].to_numpy(float)
        if (
            not np.isfinite(values).all()
            or not frame.n_beacons.between(PROTOCOL["min_beacons"], 4).all()
        ):
            raise ValueError("Invalid numeric values/beacon coverage")
        if ((frame[FEATURES] < -127) | (frame[FEATURES] > -1)).any().any():
            raise ValueError("RSSI outside the frozen contract")
    if set(train.recording) & set(holdout.recording):
        raise ValueError("Recording leakage between train and holdout")
    if set(train.analysis_row) & set(holdout.analysis_row):
        raise ValueError("Window leakage between train and holdout")
    if "cv_fold" not in train or "cv_fold" in holdout:
        raise ValueError("CV belongs exclusively to training data")
    if (
        not train.cv_fold.isin(range(5)).all()
        or train.groupby("recording").cv_fold.nunique().ne(1).any()
    ):
        raise ValueError("A recording crosses CV folds")
    if reader is not None:
        if set(train.cv_fold) != set(range(5)) or not np.array_equal(
            train.cv_fold, reader.folds(train)
        ):
            raise ValueError(
                "Persisted folds differ from the frozen recording assignment"
            )
        for role, frame in [("train", train), ("holdout", holdout)]:
            if (len(frame), frame.recording.nunique()) != (
                REFERENCE[f"expected_{role}_windows"],
                REFERENCE[f"expected_{role}_recordings"],
            ):
                raise ValueError("Frozen D1 coverage changed")


def read_partitioned(directory, manifest, role):
    root = Path(directory).resolve()
    parts, seen = [], set()
    for entry in manifest["partitions"]:
        if entry["role"] != role:
            continue
        relative = Path(entry["path"])
        target = (root / relative).resolve()
        if relative.is_absolute() or not target.is_relative_to(root) or target in seen:
            raise ValueError("Invalid or repeated partition path")
        seen.add(target)
        content = target.read_bytes()
        if hashlib.sha256(content).hexdigest() != entry["sha256"]:
            raise ValueError("Derived partition hash mismatch")
        frame = pd.read_csv(io.BytesIO(content), dtype={"date": str, "recording": str})
        if (
            len(frame) != entry["rows"]
            or set(frame.date) != {entry["date"]}
            or set(frame.recording) != {entry["recording"]}
        ):
            raise ValueError("Partition metadata mismatch")
        parts.append(frame)
    if not parts:
        raise ValueError("No partitions for requested split")
    return (
        pd.concat(parts, ignore_index=True)
        .sort_values("analysis_row")
        .reset_index(drop=True)
    )


def differential(train, holdout):
    combined = pd.concat([train, holdout], ignore_index=True)
    if (
        d1_reader.numeric_digest(combined, REFERENCE["numeric_columns"])
        != REFERENCE["features_numeric_sha256"]
    ):
        raise ValueError(
            "Prepared D1 features differ from the audited static benchmark"
        )


def _load_partitions(directory, reader):
    manifest = json.loads((directory / "manifest.json").read_text())
    train = read_partitioned(directory, manifest, "train")
    holdout = read_partitioned(directory, manifest, "holdout")
    validate_split(train, holdout, reader)
    return manifest, train, holdout


def load_prepared(directory, reader=None):
    return _load_partitions(directory, reader or d1_reader)


@contextmanager
def stage_dataset(destination, reader=None):
    """Publish a complete dataset once; interrupted writers never own the final ID."""
    destination = Path(destination).resolve()
    with tempfile.TemporaryDirectory(
        prefix=".partial-" + destination.name + "-", dir=destination.parent
    ) as directory:
        stage = Path(directory).resolve()
        if stage.parent != destination.parent:
            raise ValueError("Staging must remain beside the final output")
        yield stage
        _load_partitions(stage, reader)
        try:
            stage.rename(destination)
        except OSError:
            if not destination.is_dir():
                raise
            # A concurrent writer may have won. Accept only its complete validated data.
            _load_partitions(destination, reader)


def prepare(identifier):
    reader, acquisition, output = shared_reader()
    output.mkdir(parents=True, exist_ok=True)
    destination = dataset_path(output, identifier)
    if destination.exists():
        manifest, _, _ = load_prepared(destination, reader)
        return summary(identifier, destination, manifest)
    fixed, inventory = reader.load(acquisition)
    fixed["analysis_row"] = np.arange(len(fixed))
    train = fixed.loc[fixed.date == DATES["train_date"]].reset_index(drop=True)
    holdout = fixed.loc[fixed.date == DATES["test_date"]].reset_index(drop=True)
    train["cv_fold"] = reader.folds(train)
    validate_split(train, holdout, reader)
    corrected = holdout.loc[
        (holdout.session == "D1-miolo") & (holdout.x == -1) & (holdout.y == 1)
    ]
    if inventory.corrected_y.sum() != 1 or corrected.empty:
        raise ValueError("Missing documented P19 correction")
    differential(train, holdout)
    with stage_dataset(destination, reader) as stage:
        partitions = []
        for role, frame in [("train", train), ("holdout", holdout)]:
            for (date, recording), group in frame.groupby(
                ["date", "recording"], sort=True
            ):
                # Source recording names are constrained before becoming directory components.
                if not re.fullmatch(r"[A-Za-z0-9_-]+", recording):
                    raise ValueError("Unsafe source recording name")
                target = (
                    stage
                    / role
                    / f"date={date}"
                    / f"recording={recording}"
                    / "windows.csv"
                )
                target.parent.mkdir(parents=True, exist_ok=False)
                group.to_csv(target, index=False, mode="x")
                partitions.append(
                    {
                        "role": role,
                        "date": date,
                        "recording": recording,
                        "path": target.relative_to(stage).as_posix(),
                        "rows": len(group),
                        "sha256": sha(target),
                    }
                )
        manifest = {
            "dataset_id": identifier,
            "status": "prepared",
            "scope": REFERENCE["scope"],
            "train": {
                "date": DATES["train_date"],
                "windows": len(train),
                "recordings": int(train.recording.nunique()),
            },
            "holdout": {
                "date": DATES["test_date"],
                "windows": len(holdout),
                "recordings": int(holdout.recording.nunique()),
                "retrospective": True,
            },
            "features": FEATURES,
            "targets": ["x", "y"],
            "units": {"rssi": "dBm", "coordinates": "metres"},
            "protocol": reader.P,
            "cv": "reader.folds(train) only; holdout has no cv_fold",
            "corrections": inventory.loc[
                inventory.corrected_y, ["recording", "session", "x", "y"]
            ].to_dict("records"),
            "source_csvs": len(inventory),
            "source_rows": int(inventory.rows_raw.sum()),
            "exact_duplicate_rows_removed": int(inventory.duplicates_exact.sum()),
            "source_inventory": inventory.astype(object)
            .where(pd.notna(inventory), None)
            .to_dict("records"),
            "excluded_recordings": [],
            "acquisition_manifest_sha256": REFERENCE["selected_manifest_sha256"],
            "approved_archive_sha256": REFERENCE["archive_sha256"],
            "static_only": True,
            "partitions": partitions,
            "historical_features_exact_match": True,
            "final_partial_bins_included": True,
            "versions": {
                name: version(name) for name in ["numpy", "pandas", "scikit-learn"]
            },
            "raw_data_copied": False,
            "raw_sources_modified": False,
            "new_model_persisted": False,
        }
        (stage / "manifest.json").write_text(
            json.dumps(manifest, indent=2, allow_nan=False), encoding="utf-8"
        )
    # The winning directory was validated before rename (or after another writer won).
    winner = json.loads((destination / "manifest.json").read_bytes())
    return summary(identifier, destination, winner)


def describe(identifier):
    _, output = settings()
    destination = dataset_path(output, identifier)
    manifest, _, _ = load_prepared(destination)
    return summary(identifier, destination, manifest)


def summary(identifier, destination, manifest):
    return {
        "dataset_id": identifier,
        "manifest_path": str(destination / "manifest.json"),
        "manifest_sha256": sha(destination / "manifest.json"),
        "train": manifest["train"],
        "holdout": manifest["holdout"],
        "partition_files": len(manifest["partitions"]),
        "status": "prepared",
        "scope": manifest["scope"],
    }


def prove_consumable(identifier):
    reader, _, output = shared_reader()
    destination = dataset_path(output, identifier)
    manifest, train, holdout = load_prepared(destination, reader)
    differential(train, holdout)
    params = REFERENCE["random_forest_params"]
    fitted = reader.fit(train)
    actual = fitted.predict(holdout[FEATURES].to_numpy(float))
    actual_hash = hashlib.sha256(actual.astype("<f8").tobytes()).hexdigest()
    if actual_hash != REFERENCE["predictions_numeric_sha256"]:
        raise ValueError(
            "Retrained forest predictions differ from the 551 frozen coordinates"
        )
    receipt = {
        **summary(identifier, destination, manifest),
        "status": "ready_for_training",
        "historical_features_exact_match": True,
        "training_consumption_check": {
            "fit_entrypoint": "ml_demo.d1_reader.fit",
            "params": params,
            "train_rows": len(train),
            "test_prediction_rows": len(holdout),
            "maximum_coordinate_difference_m": 0.0,
            "holdout_used_for_selection": False,
            "predictions_numeric_sha256": actual_hash,
            "model_saved": False,
        },
        "manifest_sha256": sha(destination / "manifest.json"),
    }
    return write_readiness(destination, receipt)


def write_readiness(destination, receipt):
    """Replace only a complete receipt; a retry also repairs a legacy partial file."""
    destination = Path(destination).resolve()
    with tempfile.TemporaryDirectory(
        prefix=".readiness-", dir=destination
    ) as directory:
        stage = Path(directory).resolve()
        if stage.parent != destination:
            raise ValueError("Receipt staging escaped the dataset directory")
        temporary = stage / "readiness.json"
        temporary.write_text(
            json.dumps(receipt, indent=2, allow_nan=False), encoding="utf-8"
        )
        temporary.replace(destination / "readiness.json")
    return json.loads((destination / "readiness.json").read_text())
