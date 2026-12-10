"""Pipeline D2: preparo, experimentos no MLflow, implantação do campeão, replay MQTT e avaliação ao vivo.

Usado pela API (rotas ``/ml/d2/*``), pela DAG ``trackerapp_d2_pipeline`` e pela linha de comando:

    python -m ml_demo.d2_service prepare --dataset d2-local
    python -m ml_demo.d2_service experiments --dataset d2-local
    python -m ml_demo.d2_service replay --broker 127.0.0.1:21883

Fora do Docker o MLflow padrão é um SQLite local em ``.local/mlflow-d2`` (ignorado pelo Git).
Os brutos D2 ficam fora do repositório versionado e são montados somente para leitura.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import tempfile
from datetime import datetime, timedelta, timezone
from importlib.metadata import version
from pathlib import Path
from threading import Lock
from urllib.parse import urlparse

import numpy as np
import pandas as pd

from ml_demo import d2, d2_extras

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
EXPERIMENTS = {
    "baseline": "BluePoint D2 - Baseline",
    "search": "BluePoint D2 - Otimização de hiperparâmetros",
    "comparison": "BluePoint D2 - Comparação de modelos",
    "extras": "BluePoint D2 - Fatores de projeto",
}
REGISTERED_MODEL = "bluepoint-d2-posicao"
REPLAY_PREFIX = "d2-"
_LOCK = Lock()


# --------------------------------------------------------------------------- configuração


def input_root():
    return Path(os.environ.get("D2_INPUT_ROOT", REPO / "Fingerprints/Fingerprints")).resolve()


def output_root():
    return Path(os.environ.get("D2_OUTPUT_ROOT", ROOT / ".local/d2")).resolve()


def reference_file():
    return Path(
        os.environ.get("D2_MODEL_REFERENCE_FILE", ROOT / ".local/runtime/d2_model_reference.json")
    ).resolve()


def tracking_uri():
    default = "sqlite:///" + (ROOT / ".local/mlflow-d2/mlflow.db").as_posix()
    uri = os.environ.get("D2_MLFLOW_URI") or os.environ.get("LOCAL_MLFLOW_URI") or default
    if not uri.startswith("sqlite:"):
        host = urlparse(uri).hostname
        allowed = {"127.0.0.1", "localhost", "::1"}
        if os.environ.get("STACK_IN_DOCKER") == "1":
            allowed.add("mlflow")
        if host not in allowed:
            raise ValueError("O MLflow do D2 só aceita loopback ou o serviço do Compose")
    else:
        Path(uri.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    return uri


def dataset_dir(identifier):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}", identifier):
        raise ValueError("dataset_id inválido")
    root = output_root()
    target = (root / identifier).resolve()
    if target.parent != root:
        raise ValueError("O dataset deve ficar no diretório de saída")
    return target


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _write_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, suffix=".tmp", encoding="utf-8") as tmp:
        json.dump(payload, tmp, ensure_ascii=False, indent=2, default=_json_default)
    Path(tmp.name).replace(path)
    return payload


def _json_default(value):
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, (tuple, set)):
        return list(value)
    if isinstance(value, (pd.Timestamp, datetime)):
        return value.isoformat()
    return str(value)


# --------------------------------------------------------------------------- preparo


def prepare(identifier):
    """Ingestão + preparo: lê os brutos, limpa, agrega em janelas e publica um dataset imutável."""
    target = dataset_dir(identifier)
    manifest_path = target / "manifest.json"
    readings, meta = d2.load(input_root())
    clean, cleaning = d2.clean(readings, meta)
    frame = d2.windows(clean, meta)
    sources = dict(zip(meta.recording, meta.csv_sha256))
    if manifest_path.is_file():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest["sources_sha256"] != sources or _sha(target / "windows.csv") != manifest["windows_sha256"]:
            raise ValueError("Dataset existente diverge da fonte atual; use outro dataset_id")
        return {**manifest, "reused": True}
    target.mkdir(parents=True, exist_ok=True)
    frame.to_csv(target / "windows.csv", index=False)
    meta.drop(columns=["beacons", "started_at"]).to_csv(target / "recordings.csv", index=False)
    manifest = {
        "dataset_id": identifier,
        "scope": "D2 estático, Pixel 6a (Android 16), sala 10 x 5 m, 50 posições, 09/12/2026",
        "sources": len(sources),
        "sources_sha256": sources,
        "cleaning": cleaning,
        "windows": int(len(frame)),
        "dropped_windows": int(frame.attrs.get("dropped_windows", 0)),
        "beacons_observed": frame.n_beacons.value_counts().sort_index().to_dict(),
        "protocol": {
            "features": d2.FEATURES,
            "window_ms": d2.WINDOW_MS,
            "missing_rssi": d2.MISSING,
            "min_beacons": d2.MIN_BEACONS,
            "seed": d2.SEED,
            "spatial_test_recordings": d2.spatial_test_recordings(meta),
            "temporal_test_from_window": d2.TEMPORAL_TEST_FROM_WINDOW,
            "cv_folds": d2.CV_FOLDS,
        },
        "beacons_xy": dict(zip(d2.FEATURES, d2.beacon_positions(meta).tolist())),
        "app_calibration": {
            "reference_rssi": float(meta.reference_rssi.iloc[0]),
            "path_loss_exponent": float(meta.path_loss_exponent.iloc[0]),
        },
        "windows_sha256": _sha(target / "windows.csv"),
        "prepared_at": datetime.now(timezone.utc).isoformat(),
    }
    _write_json(manifest_path, manifest)
    return {**manifest, "reused": False}


def load_prepared(identifier):
    target = dataset_dir(identifier)
    manifest = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
    if _sha(target / "windows.csv") != manifest["windows_sha256"]:
        raise ValueError("windows.csv foi alterado depois do preparo")
    frame = pd.read_csv(target / "windows.csv", dtype={"recording": str})
    meta = pd.read_csv(target / "recordings.csv", dtype={"recording": str})
    beacons = {b: tuple(xy) for b, xy in manifest["beacons_xy"].items()}
    meta["beacons"] = [beacons] * len(meta)
    return frame, meta, manifest


# --------------------------------------------------------------------------- MLflow


def _experiment_ids(mlflow, uri):
    ids = {}
    for kind, name in EXPERIMENTS.items():
        existing = mlflow.get_experiment_by_name(name)
        if existing is not None:
            ids[kind] = existing.experiment_id
            continue
        location = None
        if uri.startswith("sqlite:"):
            location = (Path(uri.removeprefix("sqlite:///")).parent / "artifacts" / kind).as_uri()
        ids[kind] = mlflow.create_experiment(name, artifact_location=location)
    return ids


def _log_model(mlflow, model, name="model", registered=None):
    import skops.io as sio
    from mlflow.models import infer_signature

    example = pd.DataFrame([[-75.0, -78.0, -80.0, -82.0]], columns=d2.FEATURES)
    # Modelos ajustados nesta execução, exclusivamente com o D2 validado: os tipos que o
    # skops não conhece por padrão (árvores, ensembles, pipelines) são declarados explicitamente.
    trusted = sio.get_untrusted_types(data=sio.dumps(model))
    return mlflow.sklearn.log_model(
        model,
        name=name,
        serialization_format="skops",
        skops_trusted_types=trusted or None,
        signature=infer_signature(example, model.predict(example.to_numpy())),
        input_example=example,
        registered_model_name=registered,
        pip_requirements=[f"{p}=={version(p)}" for p in ("mlflow", "numpy", "scikit-learn", "skops")],
    )


def _figure(mlflow, fig, path):
    import matplotlib.pyplot as plt

    mlflow.log_figure(fig, path)
    plt.close(fig)


def _comparison_figures(mlflow, report, predictions, test):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    names = list(report["models"])
    fig, ax = plt.subplots(figsize=(8, 4))
    cv = [report["models"][n]["cv_mean_m"] for n in names]
    sp = [report["models"][n]["spatial_test"]["mean_m"] for n in names]
    pos = np.arange(len(names))
    ax.bar(pos - 0.2, cv, 0.4, label="CV agrupada (treino)")
    ax.bar(pos + 0.2, sp, 0.4, label="Holdout espacial")
    ax.set_xticks(pos, names, rotation=30)
    ax.set_ylabel("Erro médio (m)")
    ax.legend()
    fig.tight_layout()
    _figure(mlflow, fig, "figuras/erro_por_modelo.png")
    fig, ax = plt.subplots(figsize=(6, 4))
    truth = test[["x", "y"]].to_numpy()
    for name, predicted in predictions.items():
        e = np.sort(d2.errors(truth, predicted))
        ax.plot(e, np.linspace(0, 1, len(e)), label=name)
    ax.set_xlabel("Erro (m)")
    ax.set_ylabel("Fração das janelas")
    ax.legend(fontsize=8)
    fig.tight_layout()
    _figure(mlflow, fig, "figuras/ecdf_holdout_espacial.png")


def record_experiments(identifier, include_extras=True):
    with _LOCK:
        return _record_experiments(identifier, include_extras)


def _record_experiments(identifier, include_extras):
    import warnings

    import mlflow

    warnings.filterwarnings("ignore", category=UserWarning)
    frame, meta, manifest = load_prepared(identifier)
    uri = tracking_uri()
    mlflow.set_tracking_uri(uri)
    mlflow.set_registry_uri(uri)
    ids = _experiment_ids(mlflow, uri)
    report, fitted, final, predictions, test = d2.run_analysis(frame, meta, log=lambda _: None)
    tags = {"dataset_id": identifier, "windows_sha256": manifest["windows_sha256"], "dataset": "D2"}
    run_ids = {kind: {} for kind in EXPERIMENTS}

    def flat(prefix, values):
        return {f"{prefix}{k}": float(v) for k, v in values.items()}

    # Busca: uma execução-pai por família e uma filha por candidato (com os 5 folds).
    for name, candidates in report["candidates"].items():
        with mlflow.start_run(experiment_id=ids["search"], run_name=f"{name}-{d2.FAMILY[name].search}", tags={**tags, "family": name}) as parent:
            mlflow.log_params({"family": name, "strategy": d2.FAMILY[name].search, "candidates": len(candidates), "cv": "GroupKFold(5) por posição"})
            mlflow.log_dict({"space": {k: list(map(str, v)) for k, v in d2.FAMILY[name].space.items()}}, "espaco_de_busca.json")
            mlflow.log_table(
                pd.DataFrame(candidates).assign(params=lambda t: t.params.map(lambda p: json.dumps(d2.short_params(p), default=str)), fold_m=lambda t: t.fold_m.map(str)),
                "candidatos.json",
            )
            best = report["models"][name]
            mlflow.log_metrics({"best_cv_mean_m": best["cv_mean_m"], "best_cv_std_m": best["cv_std_m"]})
            for i, cand in enumerate(candidates, 1):
                with mlflow.start_run(experiment_id=ids["search"], run_name=f"{name}-{i:02d}", nested=True, tags={**tags, "family": name}):
                    mlflow.log_params({k: str(v) for k, v in d2.short_params(cand["params"]).items()} or {"params": "nenhum"})
                    mlflow.log_metrics(
                        {
                            "cv_mean_m": cand["cv_mean_m"],
                            "cv_std_m": cand["cv_std_m"],
                            "cv_train_mean_m": cand["train_mean_m"],
                            "rank": cand["rank"],
                            **{f"fold_{j}_m": v for j, v in enumerate(cand["fold_m"], 1)},
                        }
                    )
            run_ids["search"][name] = parent.info.run_id

    truth = test[["x", "y"]].to_numpy()
    for name, row in report["models"].items():
        kind = "baseline" if name in d2.REFERENCES else "comparison"
        with mlflow.start_run(experiment_id=ids[kind], run_name=name, tags={**tags, "family": name, "champion": str(name == report["champion"])}) as run:
            mlflow.log_params({**{k: str(v) for k, v in d2.short_params(row["params"]).items()}, "family": name, "train_windows": report["dataset"]["train_windows"], "test_windows": report["dataset"]["test_windows"]})
            mlflow.log_metrics(
                {
                    "cv_mean_m": row["cv_mean_m"],
                    "cv_std_m": row["cv_std_m"],
                    "cv_train_mean_m": row["cv_train_mean_m"],
                    "train_mean_m": row["train_mean_m"],
                    "overfit_gap_m": row["cv_mean_m"] - row["cv_train_mean_m"],
                    **flat("spatial_", row["spatial_test"]),
                    **flat("temporal_", row["temporal_test"]),
                    "temporal_cv_mean_m": row["temporal_cv_mean_m"],
                    **(flat("lopo_", row["lopo"]) if "lopo" in row else {}),
                }
            )
            pred = predictions[name]
            mlflow.log_table(
                test[["recording", "window", "x", "y"]].assign(x_pred=pred[:, 0], y_pred=pred[:, 1], error_m=d2.errors(truth, pred)),
                "previsoes_holdout_espacial.json",
            )
            # O campeão treinado nas 40 posições de treino é o servido: o replay das 10 posições
            # do holdout continua fora da amostra, e o erro ao vivo pode ser comparado ao offline.
            logged = _log_model(mlflow, fitted[name], registered=REGISTERED_MODEL if name == report["champion"] else None)
            if name == report["champion"]:
                saved = logged
            run_ids[kind][name] = run.info.run_id

    with mlflow.start_run(experiment_id=ids["comparison"], run_name=f"campeao-{report['champion']}-refit-50-posicoes", tags={**tags, "role": "refit_candidate", "family": report["champion"]}) as run:
        champion = report["models"][report["champion"]]
        mlflow.log_params({**{k: str(v) for k, v in d2.short_params(champion["params"]).items()}, "family": report["champion"], "refit": "50 posições (1000 janelas), não servido na demonstração", "selection_rule": report["selection_rule"]})
        mlflow.log_metrics({"cv_mean_m": champion["cv_mean_m"], **flat("spatial_", champion["spatial_test"])})
        mlflow.log_dict(report, "comparison.json")
        _comparison_figures(mlflow, report, predictions, test)
        refit = _log_model(mlflow, final, registered=REGISTERED_MODEL)
        run_ids["comparison"]["refit"] = run.info.run_id
    from mlflow.tracking import MlflowClient

    client = MlflowClient(tracking_uri=uri)
    model_version = saved.registered_model_version
    client.set_registered_model_alias(REGISTERED_MODEL, "champion", model_version)
    client.set_registered_model_alias(REGISTERED_MODEL, "refit-50-posicoes", refit.registered_model_version)

    extras = {}
    if include_extras:
        extras = _record_extras(mlflow, ids, tags, frame, meta, identifier, report)
        run_ids["extras"] = extras.pop("run_ids")

    result = {
        "dataset_id": identifier,
        "tracking_uri": uri,
        "experiments": EXPERIMENTS,
        "run_ids": run_ids,
        "champion": report["champion"],
        "champion_params": d2.short_params(report["models"][report["champion"]]["params"]),
        "model_uri": f"models:/{REGISTERED_MODEL}@champion",
        "model_version": str(model_version),
        "run_model_uri": saved.model_uri,
        "served_model_scope": "campeão ajustado nas 40 posições de treino (holdout espacial fora da amostra)",
        "refit_model_uri": f"models:/{REGISTERED_MODEL}@refit-50-posicoes",
        "models": {
            n: {
                "label": r["label"],
                "params": d2.short_params(r["params"]),
                "cv_mean_m": r["cv_mean_m"],
                "cv_std_m": r["cv_std_m"],
                "train_mean_m": r["train_mean_m"],
                "spatial_test": r["spatial_test"],
                "temporal_test": r["temporal_test"],
                "lopo": r.get("lopo"),
            }
            for n, r in report["models"].items()
        },
        "dataset": report["dataset"],
        "extras": extras,
        "finished_at": datetime.now(timezone.utc).isoformat(),
    }
    return _write_json(dataset_dir(identifier) / "experiments.json", result)


def _record_extras(mlflow, ids, tags, frame, meta, identifier, report):
    readings, raw_meta = d2.load(input_root())
    clean, _ = d2.clean(readings, raw_meta)
    rf = report["models"]["random_forest"]["params"]
    out, run_ids = {}, {}
    algo, _ = d2_extras.algorithm_complexity(frame, meta)
    with mlflow.start_run(experiment_id=ids["extras"], run_name="complexidade-do-algoritmo", tags=tags) as run:
        for _, row in algo.iterrows():
            mlflow.log_metrics({f"{row.method}_spatial_mean_m": row.spatial_mean_m, f"{row.method}_lopo_mean_m": row.lopo_mean_m})
        mlflow.log_dict(algo.attrs, "calibracoes.json")
        mlflow.log_table(algo, "algoritmos.json")
        run_ids["algorithms"] = run.info.run_id
    out["algorithms"] = algo[["method", "label", "spatial_mean_m", "spatial_p90_m", "lopo_mean_m"]].to_dict("records")
    subsets, summary = d2_extras.beacon_subsets(frame, meta, "random_forest", rf)
    with mlflow.start_run(experiment_id=ids["extras"], run_name="quantidade-de-beacons", tags=tags) as run:
        for _, row in summary.iterrows():
            mlflow.log_metrics(
                {
                    f"beacons_{row.n_beacons}_test_mean_m": row.test_mean_m,
                    f"beacons_{row.n_beacons}_cv_mean_m": row.cv_mean_m,
                    f"beacons_{row.n_beacons}_mean_test_coverage": row.mean_test_coverage,
                }
            )
        mlflow.log_table(subsets, "subconjuntos.json")
        run_ids["beacons"] = run.info.run_id
    out["beacons"] = summary.to_dict("records")
    kalman, _ = d2_extras.kalman_effect(clean, raw_meta, "random_forest", rf)
    with mlflow.start_run(experiment_id=ids["extras"], run_name="filtro-de-kalman", tags=tags) as run:
        for i, row in kalman.iterrows():
            mlflow.log_metrics(
                {
                    f"variant_{i}_cv_mean_m": row.cv_mean_m,
                    f"variant_{i}_test_mean_m": row.test_mean_m,
                    f"variant_{i}_window_median_std_db": row.window_median_std_db,
                }
            )
        chosen = kalman[kalman.selected].iloc[0]
        mlflow.log_params({"selection": "menor erro de CV agrupada no treino", "selected_variant": chosen.variant})
        mlflow.log_metrics({"selected_cv_mean_m": chosen.cv_mean_m, "selected_test_mean_m": chosen.test_mean_m})
        mlflow.log_table(kalman, "kalman.json")
        run_ids["kalman"] = run.info.run_id
    out["kalman"] = kalman[
        ["variant", "reading_std_db", "window_median_std_db", "cv_mean_m", "test_mean_m", "test_p90_m", "selected"]
    ].to_dict("records")
    out["run_ids"] = run_ids
    return out


def latest_experiments():
    root = output_root()
    found = sorted(root.glob("*/experiments.json"), key=lambda p: p.stat().st_mtime) if root.is_dir() else []
    if not found:
        raise FileNotFoundError("Nenhum experimento D2 registrado")
    return json.loads(found[-1].read_text(encoding="utf-8"))


# --------------------------------------------------------------------------- serving


class D2Predictor:
    """Mesmo contrato de entrada/saída do preditor D1, com o campeão D2 do MLflow."""

    def __init__(self, model_uri, tracking=None):
        import mlflow

        uri = tracking or tracking_uri()
        mlflow.set_tracking_uri(uri)
        mlflow.set_registry_uri(uri)
        self.model = mlflow.sklearn.load_model(model_uri)
        self.source_uri = model_uri
        info = json.loads(reference_file().read_text()) if reference_file().is_file() else {}
        self.model_id = f"d2-{info.get('champion', 'modelo')}-v{info.get('model_version', '?')}"

    def predict(self, rows):
        frame = pd.DataFrame(rows)
        if frame.empty or set(frame.columns) != set(d2.FEATURES):
            raise ValueError("São exigidas exatamente as quatro colunas RSSI do contrato")
        array = frame[d2.FEATURES].to_numpy(float)
        if not np.isfinite(array).all() or ((array < -127) | (array > -1)).any():
            raise ValueError("RSSI fora do contrato")
        output = np.asarray(self.model.predict(array))
        if output.shape != (len(frame), 2) or not np.isfinite(output).all():
            raise RuntimeError("Saída inválida do modelo D2")
        return [{"x_m": float(x), "y_m": float(y)} for x, y in output]


def activate(identifier=None):
    """Implanta o campeão registrado (alias ``champion``) e grava a referência para reinícios."""
    result = latest_experiments() if identifier is None else json.loads((dataset_dir(identifier) / "experiments.json").read_text())
    reference = {
        "model_uri": result["model_uri"],
        "model_version": result["model_version"],
        "champion": result["champion"],
        "dataset_id": result["dataset_id"],
        "tracking_uri": result["tracking_uri"],
        "activated_at": datetime.now(timezone.utc).isoformat(),
    }
    _write_json(reference_file(), reference)
    return reference


def load_active():
    if not reference_file().is_file():
        return None
    reference = json.loads(reference_file().read_text())
    return D2Predictor(reference["model_uri"], reference.get("tracking_uri"))


class PredictorRouter:
    """Mantém o modelo D1 congelado como padrão e roteia gravações ``d2-*`` ao campeão D2."""

    def __init__(self, default, d2_predictor=None):
        self.default = default
        self.d2 = d2_predictor

    @property
    def model_id(self):
        return self.default.model_id

    @property
    def source_uri(self):
        return self.default.source_uri

    def predict(self, rows):
        return self.default.predict(rows)

    def for_recording(self, recording_id):
        if recording_id.startswith(REPLAY_PREFIX):
            return self.d2  # None enquanto não houver campeão D2 implantado: a janela espera.
        return self.default


# --------------------------------------------------------------------------- aquisição simulada (MQTT)


def replay_events(recording, auto_process=False):
    """Converte uma gravação D2 em eventos do contrato ``Reading`` (embarcado simulado)."""
    readings, meta = d2.load(input_root())
    row = meta[meta.recording == recording]
    if row.empty:
        raise FileNotFoundError(f"Gravação D2 desconhecida: {recording}")
    row = row.iloc[0]
    clean, _ = d2.clean(readings[readings.recording == recording], meta[meta.recording == recording])
    start_wall = int(row.started_at.timestamp() * 1000)
    rid = REPLAY_PREFIX + recording
    events = []
    for i, r in enumerate(clean.sort_values(["t_ms", "beacon"]).itertuples()):
        delta = int(r.t_ms) - int(row.started_t_ms)
        events.append(
            {
                "eventID": f"{rid}-{i:05d}",
                "recordingID": rid,
                "observerID": "D2-REPLAY",
                "anchorID": r.beacon,
                "rssi": int(round(r.rssi)),
                "t_ms": int(r.t_ms),
                "started_t_ms": int(row.started_t_ms),
                "startedTimestampMs": start_wall,
                "seenAt": (datetime.fromtimestamp(start_wall / 1000, timezone.utc) + timedelta(milliseconds=delta)).isoformat(),
                "source": "local_replay",
                "autoProcess": auto_process,
            }
        )
    return events


def publish_replay(recordings=None, host=None, port=None, topic="tracker/D2-REPLAY/ml-readings"):
    import threading

    import paho.mqtt.client as mqtt

    if recordings is None:
        _, meta = d2.load(input_root())
        recordings = d2.spatial_test_recordings(meta)
    host = host or os.environ.get("BROKER_HOST", "127.0.0.1")
    if host not in {"127.0.0.1", "localhost", "mosquitto"}:
        raise ValueError("Broker fora do laboratório")
    port = int(port or os.environ.get("BROKER_PORT", os.environ.get("MQTT_PORT", "21883")))
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    connected = threading.Event()
    client.on_connect = lambda c, u, f, reason, p: connected.set() if not reason.is_failure else None
    client.connect(host, port, 30)
    client.loop_start()
    published = {}
    try:
        if not connected.wait(10):
            raise TimeoutError("Broker MQTT indisponível")
        for recording in recordings:
            events = replay_events(recording)
            for event in events:
                info = client.publish(topic, json.dumps(event), qos=1)
                info.wait_for_publish(10)
                if not info.is_published():
                    raise TimeoutError("PUBACK não recebido")
            published[REPLAY_PREFIX + recording] = len(events)
    finally:
        client.disconnect()
        client.loop_stop()
    return {"topic": topic, "recordings": published, "source": "local_replay", "events": sum(published.values())}


def live_evaluation(db):
    """Compara as previsões persistidas das gravações D2 reproduzidas com as marcas do chão."""
    from sqlalchemy import select

    from ml_demo.storage import Prediction

    _, meta = d2.load(input_root())
    truth = meta.set_index(REPLAY_PREFIX + meta.recording)[["x", "y", "position"]]
    rows = db.execute(
        select(Prediction).where(Prediction.recording_id.like(REPLAY_PREFIX + "%"), Prediction.status == "predicted")
    ).scalars().all()
    if not rows:
        return {"windows": 0, "recordings": [], "overall": None, "predictions": []}
    frame = pd.DataFrame(
        [{"recordingID": p.recording_id, "window": p.window_index, "x_m": p.x, "y_m": p.y, "model_id": p.model_id} for p in rows]
    ).join(truth, on="recordingID")
    frame = frame.dropna(subset=["x"])
    frame["error_m"] = d2.errors(frame[["x", "y"]].to_numpy(), frame[["x_m", "y_m"]].to_numpy())
    per = frame.groupby(["recordingID", "position"]).agg(windows=("error_m", "size"), mean_m=("error_m", "mean"), x=("x", "first"), y=("y", "first")).reset_index()
    return {
        "windows": int(len(frame)),
        "overall": d2.metrics(frame[["x", "y"]].to_numpy(), frame[["x_m", "y_m"]].to_numpy()),
        "recordings": per.to_dict("records"),
        "predictions": frame.sort_values(["recordingID", "window"]).to_dict("records"),
        "models": sorted(frame.model_id.unique()),
    }


# --------------------------------------------------------------------------- CLI


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["prepare", "experiments", "activate", "replay", "all"])
    parser.add_argument("--dataset", default="d2-local")
    parser.add_argument("--no-extras", action="store_true")
    parser.add_argument("--broker", default=None, help="host:porta do Mosquitto para o replay")
    args = parser.parse_args()
    if args.command in {"prepare", "all"}:
        result = prepare(args.dataset)
        print(json.dumps({k: result[k] for k in ("dataset_id", "windows", "cleaning", "reused")}, ensure_ascii=False))
    if args.command in {"experiments", "all"}:
        result = record_experiments(args.dataset, not args.no_extras)
        print(json.dumps({"champion": result["champion"], "model_uri": result["model_uri"], "models": {n: round(m["spatial_test"]["mean_m"], 3) for n, m in result["models"].items()}}, ensure_ascii=False))
    if args.command in {"activate", "all"}:
        print(json.dumps(activate(args.dataset), ensure_ascii=False))
    if args.command == "replay":
        host, _, port = (args.broker or "").partition(":")
        print(json.dumps(publish_replay(host=host or None, port=port or None), ensure_ascii=False))


if __name__ == "__main__":
    main()
