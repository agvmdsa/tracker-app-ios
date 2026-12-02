"""Read real DAG/database state and verify the pending batch became predictions."""

# ruff: noqa: I001 -- configuration must disable telemetry before MLflow import

import argparse
import json
import os
from pathlib import Path

from ml_demo import config as _config  # noqa: F401 -- disable telemetry before MLflow import

import httpx
import mlflow
import numpy as np
from mlflow.tracking import MlflowClient


def verify(directory):
    before = json.loads((directory / "verification-before-airflow.json").read_text())
    state = json.loads(
        (directory / "airflow-state.json").read_text(encoding="utf-8-sig")
    )
    if (
        state["dag_run"]["state"] != "success"
        or len(state["tasks"]) != 3
        or any(t["state"] != "success" for t in state["tasks"])
    ):
        raise AssertionError("Real Airflow run did not finish all three tasks")
    with httpx.Client(
        base_url=before["api_url"],
        headers={"X-API-Key": "local-lab-key"},
        trust_env=False,
        timeout=30,
    ) as client:
        rows = (
            client.get(
                "/ml/predictions",
                params={"recordingID": before["airflow_pending_recording"]},
            )
            .raise_for_status()
            .json()
        )
        if len(rows) != 3 or any(r["status"] != "predicted" for r in rows):
            raise AssertionError("Airflow did not process the persisted recording")
        for row in rows:
            direct = (
                client.post("/ml/predict", json={"rows": [row["features"]]})
                .raise_for_status()
                .json()["predictions"][0]
            )
            np.testing.assert_allclose(
                [row["x_m"], row["y_m"]], [direct["x_m"], direct["y_m"]], atol=1e-12
            )
        metrics = client.get("/ml/metrics").raise_for_status().json()
    os.environ["NO_PROXY"] = "127.0.0.1,localhost"
    mlflow.set_tracking_uri("http://127.0.0.1:" + os.environ.get("MLFLOW_PORT", "25000"))
    mlflow.set_registry_uri("http://127.0.0.1:" + os.environ.get("MLFLOW_PORT", "25000"))
    tracking = MlflowClient()
    model_run = before["model_source_uri"].split("/")[1]
    deployment = tracking.get_run(model_run)
    if deployment.data.params["new_training_performed"] != "False":
        raise AssertionError("Deployment reference mislabeled as training")
    if any(not k.startswith("fixed_reference_") for k in deployment.data.metrics):
        raise AssertionError(
            "Metrics from another fitted model were attached to the served model"
        )
    browser_receipt = directory / "browser-verification.json"
    browser = (
        json.loads(browser_receipt.read_text())
        if browser_receipt.exists()
        else {
            "verified": False,
            "reason": "Automated API checks do not verify the browser",
        }
    )
    result = {
        **before,
        "airflow_dag_run": state["dag_run"],
        "airflow_tasks": state["tasks"],
        "airflow_predicted_after_dag": len(rows),
        "airflow_batch_parity": True,
        "mlflow_deployment_run_read": model_run,
        "mlflow_reference_metrics_read": deployment.data.metrics,
        "mlflow_deployment_status": deployment.info.status,
        "final_operation_metrics": metrics,
        "dashboard_browser_verification": browser,
        "services_cleanup": "see cleanup.json after teardown",
    }
    (directory / "verification.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "status": "passed",
                "api_parity_rows": before["api_parity_rows"],
                "airflow_tasks_success": 3,
                "batch_predictions_after": len(rows),
                "events_total": metrics["events"],
                "predictions_total": metrics["predicted"],
                "mlflow_deployment_status": deployment.info.status,
            }
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    verify(args.evidence)
