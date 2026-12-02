"""Airflow 3 orchestration of the same HTTP batch processor used independently."""

from datetime import datetime, timezone

from airflow.sdk import DAG, task
from trackerapp_http import call

with DAG(
    dag_id="trackerapp_ml_batch",
    start_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
    schedule=None,
    catchup=False,
    is_paused_upon_creation=False,
    tags=["laboratory", "static", "trackerapp"],
) as dag:

    @task
    def check_model():
        health = call("/ml/health")
        if health["status"] != "ready":
            raise RuntimeError("Model not ready")
        return health["model_id"]

    @task
    def process_windows(model_id):
        result = call("/ml/process", {})
        return {"model_id": model_id, **result}

    @task
    def report_operation(result):
        metrics = call("/ml/metrics")
        return {
            "batch": result,
            "persisted_events": metrics["events"],
            "predicted_windows": metrics["predicted"],
            "scope": metrics["scope"],
        }

    report_operation(process_windows(check_model()))

if __name__ == "__main__":
    dag.test()
