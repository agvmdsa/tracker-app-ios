"""Negative gates for the specific frozen D1 preparation interface."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from ml_demo.config import FEATURES
from ml_demo.training_data import (
    dataset_path,
    read_partitioned,
    stage_dataset,
    validate_split,
    write_readiness,
)


class TrainingDataTests(unittest.TestCase):
    def test_readiness_retry_repairs_partial_and_preserves_valid_on_failure(self):
        with tempfile.TemporaryDirectory(prefix="d1-ready-") as directory:
            root = Path(directory)
            (root / "readiness.json").write_text('{"partial":')
            receipt = {"status": "ready_for_training", "rows": 872}
            self.assertEqual(write_readiness(root, receipt), receipt)
            with self.assertRaises(ValueError):
                write_readiness(root, {"nonfinite": float("nan")})
            self.assertEqual(json.loads((root / "readiness.json").read_text()), receipt)
            self.assertEqual([p.name for p in root.iterdir()], ["readiness.json"])

    def write_staged(self, stage):
        train, holdout = self.frames()
        entries = []
        for role, frame in [("train", train), ("holdout", holdout)]:
            path = stage / (role + ".csv")
            frame.to_csv(path, index=False)
            entries.append(
                {
                    "role": role,
                    "path": path.name,
                    "rows": len(frame),
                    "date": str(frame.date.iloc[0]),
                    "recording": frame.recording.iloc[0],
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                }
            )
        (stage / "manifest.json").write_text(json.dumps({"partitions": entries}))

    def test_interrupted_staging_does_not_poison_retry(self):
        with tempfile.TemporaryDirectory(prefix="d1-atomic-") as directory:
            destination = Path(directory) / "dataset"
            with self.assertRaises(RuntimeError), stage_dataset(destination) as stage:
                (stage / "partial.csv").write_text("unfinished")
                raise RuntimeError("interrupted before manifest")
            self.assertFalse(destination.exists())
            with stage_dataset(destination) as stage:
                self.write_staged(stage)
            self.assertTrue((destination / "manifest.json").exists())
            self.assertEqual(
                sorted(p.name for p in Path(directory).iterdir()), ["dataset"]
            )

    def test_missing_manifest_is_never_published(self):
        with tempfile.TemporaryDirectory(prefix="d1-no-manifest-") as directory:
            destination = Path(directory) / "dataset"
            with (
                self.assertRaises(FileNotFoundError),
                stage_dataset(destination) as stage,
            ):
                (stage / "partial.csv").write_text("unfinished")
            self.assertFalse(destination.exists())

    def test_concurrent_winner_is_revalidated(self):
        with tempfile.TemporaryDirectory(prefix="d1-winner-") as directory:
            destination = Path(directory) / "dataset"
            with stage_dataset(destination) as stage:
                self.write_staged(stage)
                destination.mkdir()
                self.write_staged(destination)
            self.assertTrue((destination / "manifest.json").exists())
            (destination / "train.csv").write_text("bad winning artifact")
            with self.assertRaises(ValueError), stage_dataset(destination) as stage:
                self.write_staged(stage)

    def frames(self):
        row = {
            "recording": "train-a",
            "session": "D1-horario",
            "date": "20261125",
            "bin": 0,
            "t_end_ms": 3000,
            "n_beacons": 4,
            "x": -1.0,
            "y": 1.0,
            **dict.fromkeys(FEATURES, -70.0),
            "analysis_row": 0,
            "cv_fold": 0,
        }
        train = pd.DataFrame(
            [row, {**row, "bin": 1, "t_end_ms": 6000, "analysis_row": 1}]
        )
        holdout = pd.DataFrame(
            [{**row, "recording": "holdout-b", "date": "20261126", "analysis_row": 2}]
        ).drop(columns="cv_fold")
        return train, holdout

    def test_valid_frames_and_string_beacon_column(self):
        train, holdout = self.frames()
        validate_split(train, holdout)
        train = train.rename(columns={"00000000": "0"})
        with self.assertRaises(ValueError):
            validate_split(train, holdout)

    def test_no_recording_or_date_contamination(self):
        train, holdout = self.frames()
        holdout.loc[0, "recording"] = "train-a"
        with self.assertRaises(ValueError):
            validate_split(train, holdout)
        train, holdout = self.frames()
        holdout.loc[0, "date"] = "20261125"
        with self.assertRaises(ValueError):
            validate_split(train, holdout)

    def test_group_fold_and_window_unique(self):
        train, holdout = self.frames()
        train.loc[1, "cv_fold"] = 1
        with self.assertRaises(ValueError):
            validate_split(train, holdout)
        train, holdout = self.frames()
        train.loc[1, "bin"] = 0
        with self.assertRaises(ValueError):
            validate_split(train, holdout)

    def test_non_d1_and_holdout_cv_are_rejected(self):
        train, holdout = self.frames()
        train.loc[0, "session"] = "Android-exploratory"
        with self.assertRaises(ValueError):
            validate_split(train, holdout)
        train, holdout = self.frames()
        holdout["cv_fold"] = 0
        with self.assertRaises(ValueError):
            validate_split(train, holdout)

    def test_artifact_hash_and_partition_metadata_checked(self):
        with tempfile.TemporaryDirectory(prefix="d1-derived-") as directory:
            root = Path(directory)
            train, _ = self.frames()
            target = root / "windows.csv"
            train.to_csv(target, index=False)
            entry = {
                "role": "train",
                "path": "windows.csv",
                "rows": 2,
                "date": "20261125",
                "recording": "train-a",
                "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
            }
            manifest = {"partitions": [entry]}
            self.assertEqual(len(read_partitioned(root, manifest, "train")), 2)
            target.write_text("tampered")
            with self.assertRaises(ValueError):
                read_partitioned(root, manifest, "train")
            entry["path"] = "../outside.csv"
            with self.assertRaises(ValueError):
                read_partitioned(root, manifest, "train")

    def test_output_directory_cannot_escape_root(self):
        with tempfile.TemporaryDirectory(prefix="d1-output-") as directory:
            root = Path(directory)
            self.assertEqual(dataset_path(root, "manual_001"), root / "manual_001")
            for name in ["../escape", "/absolute", "a/b", "", ".", "x" * 81]:
                with self.assertRaises(ValueError):
                    dataset_path(root, name)


if __name__ == "__main__":
    unittest.main()
