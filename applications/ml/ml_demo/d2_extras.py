"""Experimentos extras sobre D2 pedidos na orientação (especificação extra).

- complexidade do algoritmo com os mesmos beacons: proximidade, trilateração,
  fingerprinting 1-NN, k-NN e k-NN ponderado (van Haute et al.);
- custo × precisão variando a quantidade de beacons (4, 3, 2, 1);
- filtro de Kalman no RSSI bruto, antes e depois;
- sensibilidade ao tamanho da janela;
- estabilidade com holdouts espaciais repetidos e otimismo de folds que misturam janelas;
- comparação entre aparelhos (iPhone em D1 × Pixel 6a em D2), quando D1 estiver disponível.

Todas as funções são determinísticas (semente ``d2.SEED``) e usam o holdout espacial
e os folds agrupados de ``ml_demo.d2``.
"""

from __future__ import annotations

from itertools import combinations

import numpy as np
import pandas as pd

from ml_demo import d2


def algorithm_complexity(frame, meta):
    """Mesmos beacons e janelas, algoritmos de complexidade crescente (holdout espacial e LOPO)."""
    from sklearn.model_selection import LeaveOneGroupOut

    beacons_xy = d2.beacon_positions(meta)
    app = (float(meta.reference_rssi.iloc[0]), float(meta.path_loss_exponent.iloc[0]))
    train, test = d2.split(frame, meta, "spatial")
    rows, per_window = [], {}
    spatial, fitted = d2.physical_methods(train, test, beacons_xy, app)
    lopo = {name: np.empty((len(frame), 2)) for name in spatial}
    for tr, te in LeaveOneGroupOut().split(frame, groups=frame.recording):
        out, _ = d2.physical_methods(frame.iloc[tr], frame.iloc[te], beacons_xy, app)
        for name, value in out.items():
            lopo[name][te] = value
    for name, predicted in spatial.items():
        per_window[name] = d2.errors(test[["x", "y"]].to_numpy(), predicted)
        rows.append(
            {
                "method": name,
                "label": d2.PHYSICAL_LABELS[name],
                **{f"spatial_{k}": v for k, v in d2.metrics(test[["x", "y"]].to_numpy(), predicted).items()},
                **{f"lopo_{k}": v for k, v in d2.metrics(frame[["x", "y"]].to_numpy(), lopo[name]).items()},
            }
        )
    table = pd.DataFrame(rows)
    table.attrs["fitted_path_loss"] = {"reference_rssi": fitted[0], "exponent": fitted[1]}
    table.attrs["app_path_loss"] = {"reference_rssi": app[0], "exponent": app[1]}
    return table, pd.DataFrame(per_window)


def beacon_subsets(frame, meta, name="random_forest", params=None, physical=True):
    """Erro × número de beacons: todas as combinações de 4, 3, 2 e 1 beacon."""
    params = params or {}
    train, test = d2.split(frame, meta, "spatial")
    folds = d2.group_folds(train)
    beacons_xy = d2.beacon_positions(meta)
    rows = []
    for size in (4, 3, 2, 1):
        for subset in combinations(d2.FEATURES, size):
            cols = list(subset)
            # Janelas em que nenhum beacon do subconjunto foi visto não têm informação.
            usable_tr = train[(train[cols] > d2.MISSING).any(axis=1)]
            usable_te = test[(test[cols] > d2.MISSING).any(axis=1)]
            x_tr, y_tr = d2.arrays(usable_tr, cols)
            x_te, y_te = d2.arrays(usable_te, cols)
            model = d2.make_estimator(name, params)
            if name == "random_forest" and "max_features" in params:
                model.set_params(max_features=min(params["max_features"], size))
            cv = []
            for f_tr, f_va in folds:
                ok_tr = np.isin(train.index[f_tr], usable_tr.index)
                ok_va = np.isin(train.index[f_va], usable_tr.index)
                idx_tr, idx_va = train.index[f_tr][ok_tr], train.index[f_va][ok_va]
                m = d2.make_estimator(name, params)
                if name == "random_forest" and "max_features" in params:
                    m.set_params(max_features=min(params["max_features"], size))
                m.fit(train.loc[idx_tr, cols].to_numpy(float), train.loc[idx_tr, ["x", "y"]].to_numpy(float))
                cv.append(
                    d2.errors(
                        train.loc[idx_va, ["x", "y"]].to_numpy(float),
                        m.predict(train.loc[idx_va, cols].to_numpy(float)),
                    ).mean()
                )
            model.fit(x_tr, y_tr)
            row = {
                "n_beacons": size,
                "beacons": "+".join(b[-2:] if b != "00000000" else "00" for b in subset),
                "cv_mean_m": float(np.mean(cv)),
                "test_mean_m": float(d2.errors(y_te, model.predict(x_te)).mean()),
                "test_p90_m": float(np.quantile(d2.errors(y_te, model.predict(x_te)), 0.9)),
                "test_windows": int(len(usable_te)),
                "test_coverage": float(len(usable_te) / len(test)),
            }
            if physical and size >= 3:
                beacon_idx = [d2.FEATURES.index(b) for b in cols]
                a, n = d2.fit_path_loss(
                    usable_tr.assign(**{b: d2.MISSING for b in d2.FEATURES if b not in cols}),
                    beacons_xy,
                )
                trilat = d2.trilaterate(x_te, beacons_xy[beacon_idx], a, n)
                row["trilateration_test_mean_m"] = float(d2.errors(y_te, trilat).mean())
            rows.append(row)
    table = pd.DataFrame(rows)
    summary = (
        table.groupby("n_beacons")
        .agg(
            combos=("beacons", "size"),
            cv_mean_m=("cv_mean_m", "mean"),
            test_mean_m=("test_mean_m", "mean"),
            best_test_m=("test_mean_m", "min"),
            worst_test_m=("test_mean_m", "max"),
            min_test_windows=("test_windows", "min"),
            max_test_windows=("test_windows", "max"),
            mean_test_coverage=("test_coverage", "mean"),
        )
        .sort_index(ascending=False)
        .reset_index()
    )
    return table, summary


KALMAN_GRID = ((0.01, 16.0), (0.05, 16.0), (0.2, 16.0), (0.5, 16.0), (2.0, 16.0))


def kalman_effect(readings, meta, name="random_forest", params=None, grid=None):
    """Compara RSSI bruto e suavizado por Kalman: ruído por janela e erro de posição.

    A variante (bruto ou um q do Kalman) é escolhida pelo menor erro na validação cruzada
    agrupada, só nas posições de treino; o holdout espacial é usado uma única vez, para
    medir a escolha. A coluna ``selected`` marca a variante escolhida.
    """
    params = params or {}
    grid = grid or KALMAN_GRID
    variants = {"bruto": readings}
    for q, r in grid:
        variants[f"kalman q={q:g} r={r:g}"] = d2.apply_kalman(readings, q, r)
    rows, frames = [], {}
    for label, data in variants.items():
        frame = d2.windows(data, meta)
        frames[label] = frame
        train, test = d2.split(frame, meta, "spatial")
        cv = []
        for f_tr, f_va in d2.group_folds(train):
            m = d2.make_estimator(name, params).fit(*d2.arrays(train.iloc[f_tr]))
            x_va, y_va = d2.arrays(train.iloc[f_va])
            cv.append(d2.errors(y_va, m.predict(x_va)).mean())
        model = d2.make_estimator(name, params).fit(*d2.arrays(train))
        metrics, _ = d2.evaluate(model, test)
        within = frame[[f"std_{b}" for b in d2.FEATURES]].stack()
        series_std = data.groupby(["recording", "beacon"]).rssi.std().mean()
        # Ruído entre janelas consecutivas de uma mesma posição (o que o modelo vê).
        jitter = frame.groupby("recording")[d2.FEATURES].std().mean().mean()
        rows.append(
            {
                "variant": label,
                "reading_std_db": float(series_std),
                "within_window_std_db": float(within.mean()),
                "window_median_std_db": float(jitter),
                "cv_mean_m": float(np.mean(cv)),
                "cv_std_m": float(np.std(cv)),
                **{f"test_{k}": v for k, v in metrics.items()},
            }
        )
    table = pd.DataFrame(rows)
    table["selected"] = table.cv_mean_m == table.cv_mean_m.min()
    return table, frames


def window_sensitivity(readings, meta, sizes=(1000, 2000, 3000, 5000, 10000), name="random_forest", params=None):
    """Erro × tamanho da janela (o contrato de serving usa 3 s)."""
    params = params or {}
    rows = []
    for size in sizes:
        frame = d2.windows(readings, meta, window_ms=size)
        train, test = d2.split(frame, meta, "spatial")
        model = d2.make_estimator(name, params).fit(*d2.arrays(train))
        metrics, _ = d2.evaluate(model, test)
        rows.append(
            {
                "window_s": size / 1000,
                "windows": len(frame),
                "readings_per_window": float(frame.n_readings.mean()),
                "four_beacons": float((frame.n_beacons == 4).mean()),
                **{f"test_{k}": v for k, v in metrics.items()},
            }
        )
    return pd.DataFrame(rows)


def repeated_spatial_holdouts(frame, meta, selected, repeats=30):
    """Estabilidade: repete o holdout espacial estratificado com outras sementes."""
    rows = []
    for seed in range(repeats):
        test_ids = d2.spatial_test_recordings(meta, seed=d2.SEED + seed)
        is_test = frame.recording.isin(test_ids)
        train, test = frame[~is_test], frame[is_test]
        for name, params in selected.items():
            model = d2.make_estimator(name, params).fit(*d2.arrays(train))
            metrics, _ = d2.evaluate(model, test)
            rows.append({"seed": seed, "model": name, **metrics})
    return pd.DataFrame(rows)


def leaky_vs_grouped(frame, selected):
    """Otimismo de folds que misturam janelas da mesma posição (KFold) × folds agrupados."""
    from sklearn.model_selection import GroupKFold, KFold, cross_validate

    x, y = d2.arrays(frame)
    rows = []
    for name, params in selected.items():
        for label, cv, groups in [
            ("KFold por janela (vazamento)", KFold(5, shuffle=True, random_state=d2.SEED), None),
            ("GroupKFold por posição", GroupKFold(5, shuffle=True, random_state=d2.SEED), frame.recording),
        ]:
            scores = cross_validate(
                d2.make_estimator(name, params), x, y, cv=cv, groups=groups,
                scoring=d2.mean_error_scorer(), return_train_score=True,
            )
            rows.append(
                {
                    "model": name,
                    "cv": label,
                    "train_mean_m": float(-scores["train_score"].mean()),
                    "validation_mean_m": float(-scores["test_score"].mean()),
                    "validation_std_m": float(scores["test_score"].std()),
                }
            )
    return pd.DataFrame(rows)


def learning_curve(frame, meta, selected, fractions=(0.2, 0.4, 0.6, 0.8, 1.0), repeats=10):
    """Erro no holdout espacial × número de posições de treino (subamostradas)."""
    train, test = d2.split(frame, meta, "spatial")
    recordings = np.array(sorted(train.recording.unique()))
    rng = np.random.default_rng(d2.SEED)
    rows = []
    for fraction in fractions:
        size = max(2, int(round(fraction * len(recordings))))
        for rep in range(repeats if fraction < 1 else 1):
            chosen = rng.choice(recordings, size=size, replace=False)
            sub = train[train.recording.isin(chosen)]
            for name, params in selected.items():
                model = d2.make_estimator(name, params).fit(*d2.arrays(sub))
                metrics, _ = d2.evaluate(model, test)
                train_err = d2.errors(d2.arrays(sub)[1], model.predict(d2.arrays(sub)[0])).mean()
                rows.append(
                    {"positions": size, "rep": rep, "model": name, "train_mean_m": float(train_err), "test_mean_m": metrics["mean_m"]}
                )
    return pd.DataFrame(rows)


def path_loss_by_device(readings, meta, label, min_distance=0.5):
    """Curva RSSI × distância (uma linha por leitura) e ajuste log-distância de um aparelho."""
    beacons = meta.set_index("recording").beacons
    pos = meta.set_index("recording")[["x", "y"]]
    frame = readings[["recording", "beacon", "rssi", "t_ms"]].copy()
    bx = np.array([beacons[r][b][0] for r, b in zip(frame.recording, frame.beacon)])
    by = np.array([beacons[r][b][1] for r, b in zip(frame.recording, frame.beacon)])
    px = frame.recording.map(pos.x).to_numpy()
    py = frame.recording.map(pos.y).to_numpy()
    frame["distance_m"] = np.hypot(bx - px, by - py).clip(min_distance)
    design = np.column_stack([np.ones(len(frame)), -10 * np.log10(frame.distance_m)])
    (a, n), *_ = np.linalg.lstsq(design, frame.rssi.to_numpy(float), rcond=None)
    residual = frame.rssi - (a - 10 * n * np.log10(frame.distance_m))
    duration = (meta.ended_t_ms - meta.started_t_ms).sum() / 1000
    summary = {
        "device": label,
        "model": meta.model.iloc[0],
        "platform": meta.platform.iloc[0],
        "recordings": int(len(meta)),
        "readings": int(len(frame)),
        "reads_per_beacon_hz": float(len(frame) / duration / 4),
        "reference_rssi_1m": float(a),
        "path_loss_exponent": float(n),
        "residual_std_db": float(residual.std()),
        "rssi_mean_db": float(frame.rssi.mean()),
    }
    return frame.assign(device=label), summary
