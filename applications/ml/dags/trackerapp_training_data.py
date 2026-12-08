"""Manual D1 workflow: prepare, verify and compare models using the local API."""

import hashlib
from datetime import datetime, timezone

from airflow.sdk import DAG, get_current_context, task
from trackerapp_http import call

with DAG(
    dag_id="trackerapp_training_data",
    start_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    tags=["trackerapp", "training-data", "retrospective-D1"],
) as dag:

    @task
    def prepare_d1():
        run_id = get_current_context()["run_id"]
        identifier = "d1-" + hashlib.sha256(run_id.encode()).hexdigest()[:20]
        return call("/ml/training-datasets", {"dataset_id": identifier}, timeout=300)

    @task
    def publish_training_readiness(dataset):
        # This refit is a consumability/parity check only: no model is saved/promoted.
        return call(
            "/ml/training-datasets/" + dataset["dataset_id"] + "/verify",
            {},
            timeout=300,
        )

    @task
    def compare_models(dataset):
        return call(
            "/ml/training-datasets/" + dataset["dataset_id"] + "/experiments",
            {},
            timeout=300,
        )

    compare_models(publish_training_readiness(prepare_d1()))

if __name__ == "__main__":
    dag.test()
