"""D2 (Pixel 6a, sala 10 x 5 m, 50 posições) — leitura, preparo, validação e modelos.

Módulo puro: não importa ``ml_demo.config`` e não exige o bootstrap de serving, então é
usado igualmente pelos notebooks (``notebooks/ml/*-d2.ipynb``), pela API (rotas ``/ml/d2``)
e pela DAG ``trackerapp_d2_pipeline``. As features são as mesmas do contrato D1 (mediana
de RSSI por beacon em janelas não sobrepostas de 3 s, ausência = -105 dBm, mínimo de dois
beacons), de modo que um modelo D2 pode ser servido pelo mesmo caminho de inferência.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, RegressorMixin

BEACONS = ("00000000", "9F3C1A01", "9F3C1A02", "9F3C1A03")
FEATURES = list(BEACONS)
WINDOW_MS = 3000
MISSING = -105.0
MIN_BEACONS = 2
SEED = 20261209
ROOM = {"x": (0.0, 10.0), "y": (0.0, 5.0)}
# Últimos 20 s de cada gravação de 60 s (janelas 14..20) formam o holdout temporal.
TEMPORAL_TEST_FROM_WINDOW = 14
SPATIAL_TEST_POINTS = 10
CV_FOLDS = 5
RAW_COLUMNS = {
    "t_ms",
    "timestamp_ms",
    "model",
    "system_version",
    "beacon",
    "rssi",
    "roll",
    "pitch",
    "yaw",
    "session",
    "point",
    "x",
    "y",
}


# --------------------------------------------------------------------------- leitura


def _pairs(root: Path):
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"Diretório D2 ausente: {root}")
    pairs = []
    manifest = root / "manifest.json"
    if manifest.is_file():
        # Pacote D1 com nomes por hash (comparação entre aparelhos): o manifesto liga os pares.
        for entry in json.loads(manifest.read_text(encoding="utf-8"))["recordings"]:
            meta = json.loads((root / entry["metadata"]).read_text(encoding="utf-8"))
            pairs.append((root / entry["csv"], entry["recording"], meta))
        return pairs
    for meta_path in sorted(root.glob("*.json")):
        if meta_path.name.startswith("._") or meta_path.name == "manifest.json":
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        csv_path = root / meta.get("csv_file", meta_path.with_suffix(".csv").name)
        if not csv_path.is_file():
            csv_path = meta_path.with_suffix(".csv")
        if not csv_path.is_file():
            raise FileNotFoundError(f"CSV ausente para {meta_path.name}")
        pairs.append((csv_path, csv_path.stem, meta))
    if not pairs:
        raise FileNotFoundError(f"Nenhum par CSV/JSON em {root}")
    return pairs


def load(root, strict=True):
    """Lê todos os pares CSV/JSON. Retorna (leituras brutas, metadados por gravação).

    A gravação é identificada pelo nome do arquivo (o rótulo ``point`` se repete:
    ``P38`` aparece em (6,3) e em (5,3)), então o alvo é sempre a coordenada x/y.
    """
    frames, rows = [], []
    for csv_path, recording, meta in _pairs(root):
        raw = csv_path.read_bytes()
        frame = pd.read_csv(csv_path, dtype={"beacon": str, "node": str})
        missing = RAW_COLUMNS - set(frame.columns)
        if missing:
            raise ValueError(f"{recording}: colunas ausentes {sorted(missing)}")
        if strict and not np.allclose(frame[["x", "y"]].to_numpy(float), [meta["x"], meta["y"]]):
            raise ValueError(f"{recording}: x/y do CSV diverge do JSON")
        frame["recording"] = recording
        frames.append(frame)
        beacons = {b["id"]: b for b in meta["beacons"]}
        rows.append(
            {
                "recording": recording,
                "point": meta["point"],
                "x": float(meta["x"]),
                "y": float(meta["y"]),
                "position": f"({meta['x']:g},{meta['y']:g})",
                "started_t_ms": int(meta["started_t_ms"]),
                "ended_t_ms": int(meta["ended_t_ms"]),
                "started_at": pd.to_datetime(meta["started_timestamp_ms"], unit="ms", utc=True),
                "duration_s": (meta["ended_t_ms"] - meta["started_t_ms"]) / 1000,
                "platform": meta.get("platform"),
                "model": meta.get("model"),
                "system_version": meta.get("system_version"),
                "session": meta.get("session"),
                "center_rssi": meta["positioning"]["center_rssi"],
                "reference_rssi": meta["positioning"]["reference_rssi"],
                "path_loss_exponent": meta["positioning"]["path_loss_exponent"],
                "beacons": {k: (v["x"], v["y"]) for k, v in beacons.items()},
                "csv_sha256": hashlib.sha256(raw).hexdigest(),
            }
        )
    readings = pd.concat(frames, ignore_index=True)
    meta = pd.DataFrame(rows).sort_values("started_t_ms", kind="stable").reset_index(drop=True)
    meta["order"] = np.arange(1, len(meta) + 1)
    if not strict:
        return readings, meta
    unknown = set(readings.beacon) - set(BEACONS)
    if unknown:
        raise ValueError(f"Beacons fora do contrato: {sorted(unknown)}")
    return readings, meta


def beacon_positions(meta):
    """Coordenadas dos beacons (iguais em todas as gravações; verificado)."""
    layouts = {tuple(sorted(b.items())) for b in meta.beacons}
    if len(layouts) != 1:
        raise ValueError("A disposição dos beacons varia entre gravações")
    first = meta.beacons.iloc[0]
    return np.array([first[b] for b in BEACONS], dtype=float)


def clean(readings, meta):
    """Remove duplicatas exatas e leituras fora do intervalo [início, fim] da gravação."""
    before = len(readings)
    keep = readings.drop(columns=["node"], errors="ignore").drop_duplicates()
    duplicates = before - len(keep)
    bounds = meta.set_index("recording")[["started_t_ms", "ended_t_ms"]]
    joined = keep.join(bounds, on="recording")
    inside = joined.t_ms.between(joined.started_t_ms, joined.ended_t_ms)
    keep = keep[inside.to_numpy()].copy()
    keep["rssi"] = keep.rssi.astype(float)
    report = {
        "raw_rows": int(before),
        "exact_duplicates": int(duplicates),
        "outside_interval": int((~inside).sum()),
        "rssi_out_of_range": int((~keep.rssi.between(-127, -1)).sum()),
        "clean_rows": int(len(keep)),
    }
    keep = keep[keep.rssi.between(-127, -1)]
    return keep.reset_index(drop=True), report


# --------------------------------------------------------------------------- filtros


def kalman_1d(values, process_var=0.5, measurement_var=16.0):
    """Filtro de Kalman escalar (modelo de passeio aleatório) aplicado causalmente."""
    values = np.asarray(values, dtype=float)
    out = np.empty_like(values)
    estimate, error = values[0], measurement_var
    for i, z in enumerate(values):
        error += process_var
        gain = error / (error + measurement_var)
        estimate += gain * (z - estimate)
        error *= 1 - gain
        out[i] = estimate
    return out


def apply_kalman(readings, process_var=0.5, measurement_var=16.0):
    """Suaviza o RSSI bruto por gravação e beacon, na ordem de chegada (causal)."""
    out = readings.sort_values(["recording", "beacon", "t_ms"], kind="stable").copy()
    out["rssi_raw"] = out.rssi
    out["rssi"] = out.groupby(["recording", "beacon"], sort=False).rssi.transform(
        lambda s: kalman_1d(s.to_numpy(), process_var, measurement_var)
    )
    return out.sort_values(["recording", "t_ms", "beacon"], kind="stable").reset_index(drop=True)


# --------------------------------------------------------------------------- janelas


def windows(readings, meta, window_ms=WINDOW_MS, missing=MISSING, min_beacons=MIN_BEACONS):
    """Agrega em janelas não sobrepostas desde ``started_t_ms`` (inclui a parcial final).

    Retorna uma linha por janela com a mediana por beacon (features), o número de
    leituras e o desvio-padrão por beacon (diagnóstico) e os alvos x/y.
    """
    starts = meta.set_index("recording").started_t_ms
    frame = readings.copy()
    frame["window"] = (frame.t_ms - frame.recording.map(starts)) // window_ms
    grouped = frame.groupby(["recording", "window", "beacon"]).rssi
    median = grouped.median().unstack().reindex(columns=FEATURES)
    count = grouped.size().unstack().reindex(columns=FEATURES).fillna(0).astype(int)
    spread = grouped.std(ddof=0).unstack().reindex(columns=FEATURES)
    out = median.copy()
    out["n_beacons"] = median.notna().sum(axis=1)
    out["n_readings"] = count.sum(axis=1)
    for b in FEATURES:
        out[f"count_{b}"] = count[b]
        out[f"std_{b}"] = spread[b]
    out = out.reset_index()
    dropped = int((out.n_beacons < min_beacons).sum())
    out = out[out.n_beacons >= min_beacons].copy()
    out[FEATURES] = out[FEATURES].fillna(missing)
    info = meta.set_index("recording")[["point", "position", "x", "y", "order"]]
    out = out.join(info, on="recording")
    out.attrs["dropped_windows"] = dropped
    return out.sort_values(["order", "window"]).reset_index(drop=True)


def arrays(frame, features=FEATURES):
    return frame[list(features)].to_numpy(float), frame[["x", "y"]].to_numpy(float)


# --------------------------------------------------------------------------- divisões


def spatial_test_recordings(meta, n_test=SPATIAL_TEST_POINTS, seed=SEED):
    """Holdout espacial estratificado: 2 posições sorteadas por faixa de 2 m em x.

    As posições de teste nunca são vistas no treino, simulando um ponto da sala entre
    as marcas do fingerprint; a estratificação espalha o teste pela sala.
    """
    rng = np.random.default_rng(seed)
    blocks = (meta.x // 2).astype(int)
    per_block = n_test // blocks.nunique()
    chosen = []
    for block in sorted(blocks.unique()):
        candidates = meta.recording[blocks == block].sort_values().to_numpy()
        chosen.extend(rng.choice(candidates, size=per_block, replace=False))
    return sorted(chosen)


def split(frame, meta, kind="spatial"):
    """Retorna (treino, teste). ``spatial``: 10 posições inéditas; ``temporal``: últimos 20 s."""
    if kind == "spatial":
        test = frame.recording.isin(spatial_test_recordings(meta))
    elif kind == "temporal":
        test = frame.window >= TEMPORAL_TEST_FROM_WINDOW
    else:
        raise ValueError(kind)
    return frame[~test].reset_index(drop=True), frame[test].reset_index(drop=True)


def group_folds(frame, n_splits=CV_FOLDS, seed=SEED):
    """Folds agrupados por gravação (= posição): nenhuma posição cruza treino/validação."""
    from sklearn.model_selection import GroupKFold

    splitter = GroupKFold(n_splits=n_splits, shuffle=True, random_state=seed)
    x = np.zeros((len(frame), 1))
    return list(splitter.split(x, groups=frame.recording.to_numpy()))


# --------------------------------------------------------------------------- métricas


def errors(actual, predicted):
    return np.linalg.norm(np.asarray(actual) - np.asarray(predicted), axis=1)


def metrics(actual, predicted, groups=None):
    e = errors(actual, predicted)
    out = {
        "mean_m": float(e.mean()),
        "median_m": float(np.median(e)),
        "p90_m": float(np.quantile(e, 0.9)),
        "rmse_m": float(np.sqrt(np.mean(e**2))),
        "within_1m": float(np.mean(e <= 1)),
        "within_2m": float(np.mean(e <= 2)),
    }
    if groups is not None:
        out["macro_point_mean_m"] = float(pd.Series(e).groupby(np.asarray(groups)).mean().mean())
    return out


def mean_error_scorer():
    from sklearn.metrics import make_scorer

    return make_scorer(lambda a, p: float(errors(a, p).mean()), greater_is_better=False)


# --------------------------------------------------------------------------- modelos


@dataclass(frozen=True)
class Family:
    name: str
    label: str
    search: str  # "none" | "grid" | "random"
    space: dict
    n_iter: int = 0


# Mesmos modelos da D1: centro e beacon mais forte como referências, k-NN, CART,
# Random Forest e Ridge (o modelo linear, com padronização ajustada em cada fold).
FAMILIES = (
    Family("center", "Centro (referência)", "none", {}),
    Family("strongest", "Beacon mais forte (referência)", "none", {}),
    Family(
        "knn",
        "k-NN",
        "grid",
        {
            "n_neighbors": [1, 3, 5, 7, 11, 15, 21, 31, 41, 61, 81],
            "weights": ["uniform", "distance"],
        },
    ),
    Family(
        "tree",
        "Árvore de decisão (CART)",
        "grid",
        {"max_depth": [3, 4, 5, 6, 8, 10, None], "min_samples_leaf": [1, 5, 10, 20, 40]},
    ),
    Family(
        "random_forest",
        "Random Forest",
        "random",
        {
            "n_estimators": [100, 200, 300],
            "max_depth": [None, 6, 8, 12],
            "min_samples_leaf": [1, 2, 5, 10, 20],
            "max_features": [1, 2, 3, 4],
        },
        25,
    ),
    Family(
        "ridge",
        "Ridge",
        "grid",
        {"ridge__alpha": [0.01, 0.1, 1.0, 10.0, 100.0, 1000.0]},
    ),
)
FAMILY = {f.name: f for f in FAMILIES}
REFERENCES = {"center", "strongest"}
# Disposição dos beacons da D2 (conferida contra os JSONs em run_analysis).
BEACON_XY = ((0.0, 5.0), (0.0, 0.0), (10.0, 5.0), (10.0, 0.0))


class StrongestBeacon(RegressorMixin, BaseEstimator):
    """Referência da D1: a posição estimada é a do beacon com maior mediana de RSSI."""

    def __init__(self, beacons_xy=BEACON_XY):
        self.beacons_xy = beacons_xy

    def fit(self, x, y=None):
        self.n_features_in_ = np.asarray(x).shape[1]
        return self

    def predict(self, x):
        return strongest(np.asarray(x, dtype=float), np.asarray(self.beacons_xy, dtype=float))


def make_estimator(name, params=None):
    from sklearn.dummy import DummyRegressor
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.linear_model import Ridge
    from sklearn.neighbors import KNeighborsRegressor
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.tree import DecisionTreeRegressor

    params = dict(params or {})
    if name == "center":
        model = DummyRegressor(strategy="mean")
    elif name == "strongest":
        model = StrongestBeacon()
    elif name == "knn":
        model = KNeighborsRegressor(algorithm="brute")
    elif name == "tree":
        model = DecisionTreeRegressor(random_state=SEED)
    elif name == "random_forest":
        model = RandomForestRegressor(random_state=SEED, n_jobs=-1)
    elif name == "ridge":
        # Como na D1: padronização ajustada só no treino de cada fold, solver SVD.
        model = make_pipeline(StandardScaler(), Ridge(solver="svd"))
    else:
        raise ValueError(f"Modelo desconhecido: {name}")
    return model.set_params(**params) if params else model


def search_jobs():
    """Processos paralelos da busca: D2_N_JOBS (padrão: todos os núcleos).

    Limitar não muda o resultado (as sementes são fixas); serve para caber na memória
    de uma VM pequena do Docker Desktop.
    """
    import os

    return int(os.environ.get("D2_N_JOBS", "-1"))


def search(name, train, folds, n_jobs=None):
    """Otimiza a família com Grid/Random Search nos folds agrupados do treino."""
    n_jobs = search_jobs() if n_jobs is None else n_jobs
    from sklearn.model_selection import GridSearchCV, RandomizedSearchCV, cross_validate

    family = FAMILY[name]
    x, y = arrays(train)
    scorer = mean_error_scorer()
    if family.search == "none":
        scores = cross_validate(
            make_estimator(name), x, y, cv=folds, scoring=scorer, return_train_score=True
        )
        row = {
            "params": {},
            "cv_mean_m": float(-scores["test_score"].mean()),
            "cv_std_m": float(scores["test_score"].std()),
            "train_mean_m": float(-scores["train_score"].mean()),
            "fold_m": [float(-s) for s in scores["test_score"]],
        }
        return row, pd.DataFrame([{**row, "rank": 1}])
    common = dict(cv=folds, scoring=scorer, return_train_score=True, n_jobs=n_jobs, refit=False)
    if family.search == "grid":
        searcher = GridSearchCV(make_estimator(name), family.space, **common)
    else:
        searcher = RandomizedSearchCV(
            make_estimator(name), family.space, n_iter=family.n_iter, random_state=SEED, **common
        )
    searcher.fit(x, y)
    res = searcher.cv_results_
    table = pd.DataFrame(
        {
            "params": res["params"],
            "cv_mean_m": -res["mean_test_score"],
            "cv_std_m": res["std_test_score"],
            "train_mean_m": -res["mean_train_score"],
            "rank": res["rank_test_score"],
            "fold_m": [
                [float(-res[f"split{i}_test_score"][j]) for i in range(len(folds))]
                for j in range(len(res["params"]))
            ],
        }
    ).sort_values("rank", kind="stable")
    best = table.iloc[0].to_dict()
    best["params"] = dict(best["params"])
    return best, table.reset_index(drop=True)


def short_params(params):
    return {k.split("__")[-1]: v for k, v in params.items()}


# --------------------------------------------------------------------------- referências físicas


def strongest(x, beacons_xy):
    """Proximidade: a posição estimada é a do beacon com maior mediana de RSSI."""
    return beacons_xy[np.argmax(x, axis=1)]


def fit_path_loss(train, beacons_xy, min_distance=0.5):
    """Ajusta ``rssi = A - 10 n log10(d)`` (um A e um n comuns) por mínimos quadrados."""
    x, y = arrays(train)
    d = np.linalg.norm(y[:, None, :] - beacons_xy[None, :, :], axis=2).clip(min_distance)
    seen = x > MISSING
    design = np.column_stack([np.ones(seen.sum()), -10 * np.log10(d[seen])])
    (a, n), *_ = np.linalg.lstsq(design, x[seen], rcond=None)
    return float(a), float(n)


def trilaterate(x, beacons_xy, reference_rssi, exponent, bounds=ROOM):
    """Multilateração por mínimos quadrados ponderados (peso 1/d^2), como o app."""
    from scipy.optimize import least_squares

    lower = [bounds["x"][0], bounds["y"][0]]
    upper = [bounds["x"][1], bounds["y"][1]]
    out = np.empty((len(x), 2))
    for i, row in enumerate(x):
        seen = row > MISSING
        anchors = beacons_xy[seen]
        dist = 10 ** ((reference_rssi - row[seen]) / (10 * exponent))
        weights = 1 / np.maximum(dist, 0.5)
        start = np.clip((anchors * weights[:, None]).sum(0) / weights.sum(), lower, upper)
        if seen.sum() < 3:
            out[i] = start
            continue
        fit = least_squares(
            lambda p: weights * (np.linalg.norm(anchors - p, axis=1) - dist),
            start,
            bounds=(lower, upper),
        )
        out[i] = fit.x
    return out


def physical_methods(train, test, beacons_xy, app_calibration):
    """Proximidade, trilateração (calibração do app e ajustada) e fingerprinting (1-NN, k-NN, k-NN ponderado)."""
    from sklearn.neighbors import KNeighborsRegressor

    xt, yt = arrays(train)
    xs, _ = arrays(test)
    fitted = fit_path_loss(train, beacons_xy)
    out = {
        "proximity": strongest(xs, beacons_xy),
        "trilateration_app": trilaterate(xs, beacons_xy, *app_calibration),
        "trilateration_fit": trilaterate(xs, beacons_xy, *fitted),
    }
    for name, k, weights in [
        ("fingerprint_1nn", 1, "uniform"),
        ("fingerprint_knn", 7, "uniform"),
        ("fingerprint_wknn", 7, "distance"),
    ]:
        out[name] = KNeighborsRegressor(n_neighbors=k, weights=weights).fit(xt, yt).predict(xs)
    return out, fitted


PHYSICAL_LABELS = {
    "proximity": "Sinal mais forte (proximidade)",
    "trilateration_app": "Trilateração (calibração do app)",
    "trilateration_fit": "Trilateração (calibração ajustada)",
    "fingerprint_1nn": "Fingerprinting 1-NN",
    "fingerprint_knn": "Fingerprinting k-NN (k=7)",
    "fingerprint_wknn": "Fingerprinting k-NN ponderado (k=7)",
}


# --------------------------------------------------------------------------- análise completa


def evaluate(model, test):
    x, y = arrays(test)
    predicted = model.predict(x)
    return metrics(y, predicted, test.recording), predicted


def leave_one_position_out(frame, name, params):
    """Leave-One-Out no nível da posição (50 folds): cada posição é prevista sem ser vista."""
    from sklearn.model_selection import LeaveOneGroupOut

    x, y = arrays(frame)
    predicted = np.empty_like(y)
    for train_idx, test_idx in LeaveOneGroupOut().split(x, groups=frame.recording):
        model = make_estimator(name, params).fit(x[train_idx], y[train_idx])
        predicted[test_idx] = model.predict(x[test_idx])
    return predicted


def run_analysis(frame, meta, families=None, lopo=True, log=print):
    """Protocolo D2 completo, usado igualmente pela DAG e pelos notebooks.

    1. Holdout espacial (10 posições inéditas) — seleção só com os 5 folds agrupados do treino.
    2. Grid/Random Search por família; escolhe-se a configuração de menor erro médio de CV.
    3. Avalia cada modelo escolhido no holdout espacial e no holdout temporal (últimos 20 s).
    4. Leave-One-Position-Out com os hiperparâmetros escolhidos (estabilidade/generalização).
    5. Campeão = menor erro de CV (o teste não participa da escolha); é reajustado em
       todas as 50 posições para servir.
    """
    families = families or [f.name for f in FAMILIES]
    if not np.allclose(beacon_positions(meta), BEACON_XY):
        raise ValueError("Disposição dos beacons diferente da D2")
    train, test = split(frame, meta, "spatial")
    t_train, t_test = split(frame, meta, "temporal")
    folds = group_folds(train)
    t_folds = group_folds(t_train)
    report = {
        "dataset": {
            "windows": int(len(frame)),
            "recordings": int(frame.recording.nunique()),
            "train_windows": int(len(train)),
            "test_windows": int(len(test)),
            "test_recordings": spatial_test_recordings(meta),
            "temporal_train_windows": int(len(t_train)),
            "temporal_test_windows": int(len(t_test)),
            "seed": SEED,
            "cv_folds": CV_FOLDS,
        },
        "candidates": {},
        "models": {},
    }
    fitted, predictions = {}, {}
    for name in families:
        log(f"busca {name}")
        best, table = search(name, train, folds)
        report["candidates"][name] = table.assign(params=table.params.map(dict)).to_dict("records")
        model = fitted[name] = make_estimator(name, best["params"]).fit(*arrays(train))
        spatial, predictions[name] = evaluate(model, test)
        x_train, y_train = arrays(train)
        t_model = make_estimator(name, best["params"]).fit(*arrays(t_train))
        temporal, _ = evaluate(t_model, t_test)
        from sklearn.model_selection import cross_validate

        t_cv = cross_validate(
            make_estimator(name, best["params"]),
            *arrays(t_train),
            cv=t_folds,
            scoring=mean_error_scorer(),
        )
        row = {
            "label": FAMILY[name].label,
            "search": FAMILY[name].search,
            "params": best["params"],
            "cv_mean_m": float(best["cv_mean_m"]),
            "cv_std_m": float(best["cv_std_m"]),
            "cv_fold_m": list(best["fold_m"]),
            "cv_train_mean_m": float(best["train_mean_m"]),
            "train_mean_m": float(errors(y_train, model.predict(x_train)).mean()),
            "spatial_test": spatial,
            "temporal_cv_mean_m": float(-t_cv["test_score"].mean()),
            "temporal_test": temporal,
            "candidates": int(len(table)),
        }
        if lopo:
            log(f"LOPO {name}")
            lopo_pred = leave_one_position_out(frame, name, best["params"])
            row["lopo"] = metrics(frame[["x", "y"]].to_numpy(), lopo_pred, frame.recording)
            per_point = pd.Series(errors(frame[["x", "y"]].to_numpy(), lopo_pred)).groupby(
                frame.recording.to_numpy()
            ).mean()
            row["lopo_point_std_m"] = float(per_point.std())
        report["models"][name] = row
    learned = [n for n in families if n not in REFERENCES]
    champion = min(learned, key=lambda n: report["models"][n]["cv_mean_m"])
    report["champion"] = champion
    report["selection_rule"] = "menor erro euclidiano médio nos 5 folds agrupados do treino espacial"
    final = make_estimator(champion, report["models"][champion]["params"]).fit(*arrays(frame))
    return report, fitted, final, predictions, test
