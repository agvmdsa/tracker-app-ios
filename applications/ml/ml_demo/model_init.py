"""Seed the demo's local MLflow server with the previously verified package, not new training."""

import json
import os
from pathlib import Path
from urllib.parse import urlparse

import mlflow

from ml_demo.config import ASSETS, PROVENANCE, local_host


def main():
    uri = os.environ.get("LOCAL_MLFLOW_URI", "http://127.0.0.1:" + os.environ.get("MLFLOW_PORT", "25000"))
    local_host(urlparse(uri).hostname)
    mlflow.set_tracking_uri(uri)
    mlflow.set_registry_uri(uri)
    mlflow.set_experiment("TrackerApp-verified-static-demo")
    with mlflow.start_run(
        run_name="verified_package_not_new_training",
        tags={
            "role": "deployment_reference",
            "scope": PROVENANCE["scope"],
            "data_source": "prior_verified_local_evaluation",
        },
    ) as run:
        mlflow.log_params(
            {
                "source_model_id": PROVENANCE["model_id"],
                "source_training_run": PROVENANCE["source_run_id"],
                "training_date": "2026-11-25",
                "new_training_performed": False,
            }
        )
        for row in PROVENANCE["evaluation_reference"]:
            prefix = row["scenario"] + "_reference_"
            mlflow.log_metrics(
                {
                    prefix + key: float(row[key])
                    for key in ["mean_m", "median_m", "p90_m", "within_1m"]
                }
            )
        mlflow.log_artifacts(str(ASSETS / "model"), "verified_static_package")
        mlflow.log_artifact(str(ASSETS / "input_contract.json"))
        mlflow.log_artifact(str(ASSETS / "provenance.json"))
        reference = {
            "tracking_uri": uri,
            "model_uri": f"runs:/{run.info.run_id}/verified_static_package",
            "run_id": run.info.run_id,
            "source_model_id": PROVENANCE["model_id"],
        }
    destination = Path(os.environ.get("MODEL_URI_FILE", "/state/model_reference.json"))
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(reference), encoding="utf-8")
    print(json.dumps(reference))


if __name__ == "__main__":
    main()
