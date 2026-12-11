"""D2 de ponta a ponta: ingestão/preparo → experimentos no MLflow → implantação do campeão →
aquisição simulada por MQTT (replay das posições do holdout) → inferência em lote → avaliação."""

import hashlib
import time
from datetime import datetime, timezone

from airflow.sdk import DAG, get_current_context, task
from trackerapp_http import call

with DAG(
    dag_id="trackerapp_d2_pipeline",
    start_date=datetime(2026, 12, 1, tzinfo=timezone.utc),
    schedule=None,
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=False,
    tags=["trackerapp", "D2", "training", "inference"],
) as dag:

    @task
    def prepare_d2():
        run_id = get_current_context()["run_id"]
        identifier = "d2-" + hashlib.sha256(run_id.encode()).hexdigest()[:20]
        result = call("/ml/d2/datasets", {"dataset_id": identifier}, timeout=300)
        return {"dataset_id": identifier, "windows": result["windows"], "cleaning": result["cleaning"]}

    @task
    def run_experiments(dataset):
        # Baseline, Grid/Random Search, comparação, LOPO e extras; registra o campeão no MLflow.
        result = call(f"/ml/d2/datasets/{dataset['dataset_id']}/experiments", {}, timeout=3600)
        return {
            "dataset_id": dataset["dataset_id"],
            "champion": result["champion"],
            "model_uri": result["model_uri"],
            "spatial_mean_m": {n: round(m["spatial_test"]["mean_m"], 3) for n, m in result["models"].items()},
        }

    @task
    def deploy_champion(experiments):
        return call("/ml/d2/activate", {"dataset_id": experiments["dataset_id"]}, timeout=300)

    @task
    def replay_holdout(deployed):
        # Sistema embarcado simulado: publica no Mosquitto as leituras das 10 posições do holdout.
        published = call("/ml/d2/replay", {}, timeout=600)
        return {"model_id": deployed["model_id"], **published}

    @task
    def process_windows(published):
        expected = published["events"]
        for _ in range(60):  # O consumidor MQTT persiste os eventos de forma assíncrona.
            events = call("/ml/metrics")["events_by_recording"]
            stored = sum(events.get(r, 0) for r in published["recordings"])
            if stored >= expected:
                break
            time.sleep(2)
        else:
            raise RuntimeError(f"Consumidor persistiu {stored} de {expected} eventos")
        return call("/ml/process", {})

    @task
    def evaluate_live(processed):
        live = call("/ml/d2/live")
        if not live["windows"]:
            raise RuntimeError("Nenhuma janela D2 prevista")
        return {"processed": processed, "windows": live["windows"], "overall": live["overall"], "models": live["models"]}

    evaluate_live(process_windows(replay_holdout(deploy_champion(run_experiments(prepare_d2())))))

if __name__ == "__main__":
    dag.test()
