"""Prova local (sem Docker) do fluxo D2 da DAG ``trackerapp_d2_pipeline``, pela própria API.

Executa em processo, com SQLite e MLflow SQLite em ``.local/``: preparo → experimentos → implantação
do campeão → eventos do replay D2 pela rota de ingestão (o mesmo ``ingest`` que o consumidor MQTT
usa) → processamento em lote → avaliação ao vivo. Confere a paridade: as previsões persistidas
pelo pipeline operacional devem ser idênticas às do modelo offline para as mesmas janelas.

    cd applications/ml && python verify_d2_local.py [--skip-experiments]

Requer o bootstrap de serving do D1 (o roteador mantém o D1 como padrão) e os brutos D2.
"""

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EVIDENCE = ROOT / ".local/evidence/d2-local-verification.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", default="d2-local")
    parser.add_argument("--skip-experiments", action="store_true", help="reaproveita experiments.json existente")
    args = parser.parse_args()
    database = ROOT / ".local/runtime/d2-verification.sqlite"
    database.parent.mkdir(parents=True, exist_ok=True)
    database.unlink(missing_ok=True)
    os.environ.update(
        DATABASE_URL="sqlite:///" + database.as_posix(),
        API_KEY=os.environ.get("API_KEY", "local-lab-key"),
        MLFLOW_DISABLE_AGENT_HINT="1",
    )
    sys.path.insert(0, str(ROOT))
    import numpy as np
    from fastapi.testclient import TestClient

    from ml_demo import d2, d2_service
    from ml_demo.api import app

    headers = {"X-API-Key": os.environ["API_KEY"]}
    with TestClient(app) as client:
        def call(path, payload=None):
            response = client.post(path, json=payload, headers=headers) if payload is not None else client.get(path, headers=headers)
            if response.status_code >= 300:
                raise SystemExit(f"{path}: {response.status_code} {response.text[:300]}")
            return response.json()

        prepared = call("/ml/d2/datasets", {"dataset_id": args.dataset})
        if not args.skip_experiments or not (d2_service.dataset_dir(args.dataset) / "experiments.json").is_file():
            call(f"/ml/d2/datasets/{args.dataset}/experiments", {})
        deployed = call("/ml/d2/activate", {"dataset_id": args.dataset})
        _, meta = d2.load(d2_service.input_root())
        holdout = d2.spatial_test_recordings(meta)
        sent = 0
        for recording in holdout:
            events = d2_service.replay_events(recording)
            for i in range(0, len(events), 1000):
                result = call("/ml/readings", events[i:i + 1000])
                sent += result["inserted"]
        processed = call("/ml/process", {})
        live = call("/ml/d2/live")

        # Paridade: o mesmo campeão, offline, nas mesmas janelas do preparo D2.
        frame, prepared_meta, _ = d2_service.load_prepared(args.dataset)
        model = d2_service.D2Predictor(deployed["model_uri"]).model
        offline = frame[frame.recording.isin(holdout)].assign(recordingID=lambda f: d2_service.REPLAY_PREFIX + f.recording)
        offline[["ox", "oy"]] = model.predict(offline[d2.FEATURES].to_numpy(float))
        joined = offline.merge(
            __import__("pandas").DataFrame(live["predictions"]),
            left_on=["recordingID", "window"],
            right_on=["recordingID", "window"],
        )
        diff = float(np.abs(joined[["ox", "oy"]].to_numpy() - joined[["x_m", "y_m"]].to_numpy()).max())
        offline_common = d2.metrics(joined[["x_x", "y_x"]].to_numpy(), joined[["ox", "oy"]].to_numpy())
    evidence = {
        "dataset_id": args.dataset,
        "prepared_windows": prepared["windows"],
        "deployed": deployed,
        "replayed_recordings": len(holdout),
        "events_inserted": sent,
        "windows_created": processed["created"],
        "live_windows": live["windows"],
        "live_metrics": live["overall"],
        "offline_metrics_same_windows": offline_common,
        "max_abs_coordinate_difference_m": diff,
        "parity": diff < 1e-9,
        "note": "Janelas abertas (a última de cada gravação) não são fechadas pelo processamento em lote.",
    }
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE.write_text(json.dumps(evidence, indent=2, ensure_ascii=False))
    print(json.dumps(evidence, indent=2, ensure_ascii=False))
    if not evidence["parity"]:
        raise SystemExit("Falha de paridade entre o pipeline operacional e o modelo offline")


if __name__ == "__main__":
    main()
