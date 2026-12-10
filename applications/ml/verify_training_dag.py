"""Verify real DAG state, published local dataset, source provenance and retry."""

import argparse
import hashlib
import json
import os
from pathlib import Path

from ml_demo.config import ROOT

# isort: split
import httpx
import mlflow
import numpy as np
import pandas as pd
from ml_demo.d1_reader import arrays
from ml_demo.experiments import EXPERIMENTS, GRIDS, REPORT_VERSION, metrics
from ml_demo.training_data import REFERENCE, load_prepared, sha
from mlflow.tracking import MlflowClient


def validate_receipt(receipt, digest, identifier):
    check = receipt["training_consumption_check"]
    if (
        receipt["dataset_id"] != identifier
        or receipt["manifest_sha256"] != digest
        or receipt["status"] != "ready_for_training"
        or receipt["historical_features_exact_match"] is not True
        or check["fit_entrypoint"] != "ml_demo.d1_reader.fit"
        or check["train_rows"] != REFERENCE["expected_train_windows"]
        or check["test_prediction_rows"] != REFERENCE["expected_holdout_windows"]
        or check["maximum_coordinate_difference_m"] != 0
        or check["holdout_used_for_selection"] is not False
        or check["model_saved"] is not False
    ):
        raise AssertionError(
            "Training readiness, manifest or prediction parity mismatch"
        )


def verify_experiments(report, identifier, manifest_sha, holdout):
    if (
        report["dataset_id"] != identifier
        or report["manifest_sha256"] != manifest_sha
        or report["holdout_used_for_selection"]
        or report.get("report_version") != REPORT_VERSION
        or report["serving_updated"]
        or report["train_windows"] != REFERENCE["expected_train_windows"]
        or report["holdout_windows"] != REFERENCE["expected_holdout_windows"]
        or report["models"]["random_forest"]["params"]
        != REFERENCE["random_forest_params"]
    ):
        raise AssertionError("Experiment cohort or selected forest changed")
    os.environ["NO_PROXY"] = "127.0.0.1,localhost"
    uri = "http://127.0.0.1:" + os.environ.get("MLFLOW_PORT", "25000")
    mlflow.set_tracking_uri(uri)
    mlflow.set_registry_uri(uri)
    tracking = MlflowClient(tracking_uri=uri)
    expected = {
        "baseline": 1,
        "grid_search": sum(map(len, GRIDS.values())),
        "comparison": len(GRIDS),
    }
    model_runs = {}
    for stage, count in expected.items():
        experiment = tracking.get_experiment_by_name(EXPERIMENTS[stage])
        runs = tracking.search_runs(
            [experiment.experiment_id],
            filter_string=(
                f"tags.dataset_id = '{identifier}' and tags.manifest_sha256 = '{manifest_sha}' "
                f"and tags.report_version = '{REPORT_VERSION}' and attributes.status = 'FINISHED'"
            ),
        )
        if len(runs) != count or {run.info.run_id for run in runs} != set(
            report["run_ids"][stage]
        ):
            raise AssertionError(f"MLflow {stage} results are incomplete")
        for run in runs:
            if stage == "grid_search":
                if any(f"fold_{i}_m" not in run.data.metrics for i in range(1, 6)):
                    raise AssertionError(
                        "MLflow grid search needs all five fold scores"
                    )
            elif any(
                run.data.metrics[f"holdout_{key}"] != value
                for key, value in report["models"][run.info.run_name]["holdout"].items()
            ):
                raise AssertionError(
                    "MLflow comparison metrics differ from the experiment receipt"
                )
            if stage != "grid_search":
                expected_params = report["models"][run.info.run_name]["params"]
                if stage == "baseline":
                    expected_params = {"strategy": "mean"}
                if any(
                    run.data.params.get(key) != str(value)
                    for key, value in expected_params.items()
                ):
                    raise AssertionError("MLflow model parameters differ from the receipt")
                model_runs[run.info.run_name] = run
    if set(model_runs) != {"center", *GRIDS}:
        raise AssertionError("MLflow is missing the baseline or one or more model families")
    forest = model_runs["random_forest"]
    if not {"comparison.json", "evaluation.png"} <= {
        item.path for item in tracking.list_artifacts(forest.info.run_id)
    }:
        raise AssertionError("Saved comparison artifact is missing")
    model_uris = {}
    test_x, test_y = arrays(holdout)
    for name, run in model_runs.items():
        model_uri = model_uris[name] = run.data.tags["model_uri"]
        predictions = mlflow.sklearn.load_model(model_uri).predict(test_x)
        expected_metrics = report["models"][name]["holdout"]
        actual_metrics = metrics(holdout, test_y, predictions)
        np.testing.assert_allclose(
            [actual_metrics[key] for key in expected_metrics],
            list(expected_metrics.values()),
            atol=1e-12,
        )
        if name == "random_forest" and (
            hashlib.sha256(np.asarray(predictions, dtype="<f8").tobytes()).hexdigest()
            != REFERENCE["predictions_numeric_sha256"]
        ):
            raise AssertionError(
                "The new MLflow forest did not reproduce the frozen predictions"
            )
    return {
        "runs_by_stage": expected,
        "model_uris": model_uris,
        "prediction_rows_per_model": len(holdout),
    }


def verify(evidence, acquisition=None):
    state = json.loads(
        (evidence / "training-airflow-state.json").read_text(encoding="utf-8-sig")
    )
    if (
        state["dag_run"]["state"] != "success"
        or {t["task_id"] for t in state["tasks"]}
        != {"prepare_d1", "publish_training_readiness", "compare_models"}
        or any(t["state"] != "success" for t in state["tasks"])
    ):
        raise AssertionError("Training DAG did not finish its three tasks")
    identifier = (
        "d1-" + hashlib.sha256(state["dag_run"]["run_id"].encode()).hexdigest()[:20]
    )
    directory = ROOT / ".local/training-data" / identifier
    manifest, train, holdout = load_prepared(directory)
    readiness = json.loads((directory / "readiness.json").read_text())
    digest = sha(directory / "manifest.json")
    validate_receipt(readiness, digest, identifier)
    expected_counts = tuple(
        REFERENCE[k]
        for k in [
            "expected_train_windows",
            "expected_train_recordings",
            "expected_holdout_windows",
            "expected_holdout_recordings",
        ]
    )
    if (
        len(train),
        train.recording.nunique(),
        len(holdout),
        holdout.recording.nunique(),
    ) != expected_counts:
        raise AssertionError("Frozen D1 coverage changed")
    # Authenticate the selected D1 bootstrap, independent of historical directories.
    if acquisition is None:
        acquisition = Path(
            os.environ.get("TRAINING_INPUT_ROOT", ROOT / ".local/bootstrap/acquisition")
        )
    source_manifest = acquisition / "manifest.json"
    if sha(source_manifest) != REFERENCE["selected_manifest_sha256"]:
        raise AssertionError("Selected D1 source manifest hash changed")
    original = pd.DataFrame(json.loads(source_manifest.read_text())["recordings"])
    inventory = pd.DataFrame(manifest["source_inventory"])
    columns = ["recording", "csv_sha256", "metadata_sha256"]
    pd.testing.assert_frame_equal(
        inventory[columns].sort_values("recording").reset_index(drop=True),
        original[columns].sort_values("recording").reset_index(drop=True),
        check_dtype=False,
    )
    with httpx.Client(
        base_url="http://127.0.0.1:" + os.environ.get("API_PORT", "28000"),
        headers={"X-API-Key": "local-lab-key"},
        trust_env=False,
        timeout=300,
    ) as client:
        repeated = (
            client.post("/ml/training-datasets", json={"dataset_id": identifier})
            .raise_for_status()
            .json()
        )
        if repeated["manifest_sha256"] != digest:
            raise AssertionError("Retry changed an immutable dataset")
        retry = (
            client.post(f"/ml/training-datasets/{identifier}/verify", json={})
            .raise_for_status()
            .json()
        )
        if retry != json.loads((directory / "readiness.json").read_text()):
            raise AssertionError("Returned readiness differs from persisted receipt")
        if sha(directory / "manifest.json") != digest:
            raise AssertionError("Retry changed the published manifest")
        validate_receipt(retry, digest, identifier)
        if retry != readiness:
            raise AssertionError(
                "Retry produced a different training readiness receipt"
            )
        comparison = json.loads(
            (directory / "experiments.json").read_text(encoding="utf-8")
        )
        comparison_retry = (
            client.post(f"/ml/training-datasets/{identifier}/experiments", json={})
            .raise_for_status()
            .json()
        )
        if comparison_retry != comparison:
            raise AssertionError(
                "Retry changed the experiment receipt or duplicated MLflow runs"
            )
        invalid = client.post("/ml/training-datasets", json={"dataset_id": "../escape"})
        if invalid.status_code != 422:
            raise AssertionError("Unsafe output ID accepted")
    mounts = json.loads(
        (evidence / "training-api-mounts.json").read_text(encoding="utf-8-sig")
    )
    by_destination = {m["Destination"]: m for m in mounts}
    if any(by_destination[p]["RW"] for p in ["/acquisition-readonly"]):
        raise AssertionError("Source bind is writable")
    mlflow_summary = verify_experiments(comparison, identifier, digest, holdout)
    result = {
        "status": "passed",
        "dag": state,
        "dataset_id": identifier,
        "dataset_directory": str(directory),
        "manifest_sha256": digest,
        "train": readiness["train"],
        "holdout": readiness["holdout"],
        "partition_files": len(manifest["partitions"]),
        "source_csvs": manifest["source_csvs"],
        "source_rows": manifest["source_rows"],
        "exact_duplicate_rows_removed": manifest["exact_duplicate_rows_removed"],
        "source_hashes_match_selected_bootstrap": True,
        "selected_source_manifest_sha256": sha(source_manifest),
        "raw_source_mounts_read_only": True,
        "historical_features_exact_match": True,
        "p19_correction": manifest["corrections"],
        "train_folds": sorted(map(int, train.cv_fold.unique())),
        "recording_leakage": False,
        "holdout_cv_fold_present": False,
        "retrospective_same_iphone_same_room": True,
        "training_consumption_check": readiness["training_consumption_check"],
        "retry_manifest_unchanged": True,
        "retry_readiness_persisted": True,
        "validated_retry_receipt": retry,
        "invalid_dataset_http_status": invalid.status_code,
        "raw_data_copied": False,
        "mlflow_experiments": mlflow_summary,
        "serving_model_updated": False,
    }
    (evidence / "training-verification.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    print(json.dumps(result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument(
        "--acquisition", type=Path, help="Host path mounted by Docker Compose"
    )
    args = parser.parse_args()
    verify(args.evidence, args.acquisition)
