"""Seção 4 do artigo BluePoint: curvas de validação, diagnóstico, LORO/LOPO e comparação.

Funções usadas pelo notebook ``curvas-validacao.ipynb``. Atributos: só as quatro medianas de
RSSI por janela de 3 s (ausente = -105 dBm). Validação sempre agrupada:

- D1: 5 folds por gravação do protocolo congelado (só 25/11, semente 20261201); teste em 26/11.
  CV = média por gravação das previsões fora do fold (a métrica de seleção do protocolo).
- D2: holdout espacial de 10 posições (semente 20261209), fora das curvas e da busca;
  GroupKFold(5) por posição nas 40 restantes; LOPO com as 50 posições.

Os hiperparâmetros campeões (os de treino-d1.ipynb e treino-d2.ipynb) não são trocados aqui; as curvas só os
situam. Nenhum hiperparâmetro é re-selecionado dentro de LORO/LOPO.
"""

from __future__ import annotations

import os

for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
             "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_var, "1")

import warnings
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, delayed
from sklearn.base import BaseEstimator, RegressorMixin
from sklearn.compose import TransformedTargetRegressor
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import AdaBoostRegressor, RandomForestRegressor
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import Ridge
from sklearn.neighbors import KNeighborsRegressor
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeRegressor
from threadpoolctl import threadpool_limits

from ml_demo import d1_reader, d2

N_JOBS = int(os.environ.get("SECAO4_N_JOBS", "8"))
# O k-NN por força bruta do scikit-learn desempata vizinhos equidistantes pela ordem em que
# o cálculo paralelo (OpenMP) os encontra, e as medianas de RSSI são múltiplos de 0,5 dBm,
# então há muitos empates. Com 4 threads OpenMP o resultado reproduz os notebooks
# publicados (Apêndice A), como em filtros-temporais-d2.ipynb; com 1 thread a CV da D1
# muda de 1,871 para 1,864 m. Fixamos 4.
KNN_OMP_THREADS = int(os.environ.get("SECAO4_KNN_OMP_THREADS", "4"))
SEED = {"D1": int(d1_reader.REFERENCE["seed"]), "D2": int(d2.SEED)}
FEATURES = list(d1_reader.BEACONS)
assert FEATURES == list(d2.FEATURES)
# Coordenadas dos beacons na ordem de FEATURES (conferidas pelos leitores contra os JSONs).
BEACONS_XY = {
    "D1": np.array([[2.5, 2.5], [2.5, -2.5], [-2.5, 2.5], [-2.5, -2.5]]),
    "D2": np.array(d2.BEACON_XY, dtype=float),
}

# Configurações campeãs (as dos notebooks de treino; não trocar).
CHAMPION = {
    "D1": {
        "knn": {"k": 11, "weights": "uniform"},
        "cart": {"depth": 4, "leaf": 5},
        "rf": {"trees": 48, "depth": 10, "leaf": 5, "features": 2},
        "ridge": {"alpha": 0.1},
    },
    "D2": {
        "knn": {"k": 31, "weights": "distance"},
        "cart": {"depth": 5, "leaf": 10},
        "rf": {"trees": 300, "depth": 6, "leaf": 1, "features": 4},
        "ridge": {"alpha": 0.01},
    },
}
LABEL = {
    "center": "Centro", "strongest": "Beacon mais forte", "knn": "k-NN", "cart": "CART",
    "rf": "Random Forest", "ridge": "Ridge", "ada": "AdaBoost", "mlp": "MLP",
}


# --------------------------------------------------------------------------- modelos


class AdaBoostXY(RegressorMixin, BaseEstimator):
    """AdaBoost.R2 (perda linear) com árvores rasas, um regressor por coordenada.

    ``staged_predict`` devolve a previsão após cada iteração; como a sequência de
    reamostragens não depende do total de iterações, a previsão no estágio t é a mesma de
    um modelo ajustado com ``n_estimators = t``.
    """

    def __init__(self, n_estimators=50, max_depth=3, learning_rate=1.0, random_state=None):
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.learning_rate = learning_rate
        self.random_state = random_state

    def _one(self):
        return AdaBoostRegressor(
            DecisionTreeRegressor(max_depth=self.max_depth, random_state=self.random_state),
            n_estimators=self.n_estimators, learning_rate=self.learning_rate,
            loss="linear", random_state=self.random_state,
        )

    def fit(self, x, y):
        y = np.asarray(y, dtype=float)
        self.models_ = [self._one().fit(x, y[:, j]) for j in range(y.shape[1])]
        self.n_features_in_ = np.asarray(x).shape[1]
        return self

    def predict(self, x):
        return np.column_stack([m.predict(x) for m in self.models_])

    def staged_predict(self, x, stages):
        """Previsões nos estágios pedidos (o último, se o boosting tiver parado antes).

        Reimplementa a mediana ponderada de ``AdaBoostRegressor._get_median_predict`` com as
        previsões de cada árvore calculadas uma só vez (o ``staged_predict`` do scikit-learn
        recalcula todas as árvores a cada estágio); ``tests`` no notebook confere a igualdade.
        """
        out = {s: [] for s in stages}
        n = np.asarray(x).shape[0]
        for m in self.models_:
            preds = np.array([e.predict(x) for e in m.estimators_]).T  # (n, T)
            for s in stages:
                limit = min(s, preds.shape[1])
                p = preds[:, :limit]
                order = np.argsort(p, axis=1)
                cdf = np.cumsum(m.estimator_weights_[:limit][order], axis=1)
                above = cdf >= 0.5 * cdf[:, -1][:, None]
                pick = order[np.arange(n), above.argmax(axis=1)]
                out[s].append(p[np.arange(n), pick])
        return {s: np.column_stack(v) for s, v in out.items()}


def make(name, base, **p):
    """Estimador de uma família com hiperparâmetros explícitos (semente da base)."""
    seed = SEED[base]
    if name == "center":
        return DummyRegressor(strategy="mean")
    if name == "strongest":
        return d2.StrongestBeacon(beacons_xy=tuple(map(tuple, BEACONS_XY[base])))
    if name == "knn":
        return KNeighborsRegressor(n_neighbors=p["k"], weights=p.get("weights", "uniform"),
                                   algorithm="brute", n_jobs=1)
    if name == "cart":
        return DecisionTreeRegressor(max_depth=p["depth"], min_samples_leaf=p["leaf"],
                                     random_state=seed)
    if name == "rf":
        return RandomForestRegressor(n_estimators=p["trees"], max_depth=p["depth"],
                                     min_samples_leaf=p["leaf"], max_features=p["features"],
                                     bootstrap=True, random_state=seed, n_jobs=1)
    if name == "ridge":
        return make_pipeline(StandardScaler(), Ridge(alpha=p["alpha"], solver="svd"))
    if name == "ada":
        return AdaBoostXY(n_estimators=p["n"], max_depth=p["depth"],
                          learning_rate=p["lr"], random_state=seed)
    if name == "mlp":
        # Padronização das entradas e dos alvos ajustada dentro de cada partição.
        net = MLPRegressor(hidden_layer_sizes=(p["hidden"],), alpha=p["alpha"],
                           max_iter=2000, random_state=seed)
        return TransformedTargetRegressor(regressor=make_pipeline(StandardScaler(), net),
                                          transformer=StandardScaler())
    raise ValueError(name)


# --------------------------------------------------------------------------- dados


@dataclass
class Base:
    """Treino da seleção (com folds agrupados), teste e metadados de uma base."""

    name: str
    x: np.ndarray
    y: np.ndarray
    groups: np.ndarray            # gravação de cada janela de treino
    folds: list                   # [(idx_treino, idx_validação)] agrupados
    weight: str                   # "recording" (D1) ou "window" (D2)
    test_x: np.ndarray
    test_y: np.ndarray
    test_groups: np.ndarray
    frame: pd.DataFrame = field(repr=False, default=None)        # treino (janelas)
    test_frame: pd.DataFrame = field(repr=False, default=None)
    all_frame: pd.DataFrame = field(repr=False, default=None)    # D2: as 50 posições
    meta: pd.DataFrame = field(repr=False, default=None)


def load_d1(acquisition):
    frames, inventory = d1_reader.load(Path(acquisition))
    dates = d1_reader.REFERENCE["fixed_split"]
    train = frames.loc[frames.date == dates["train_date"]].reset_index(drop=True)
    test = frames.loc[frames.date == dates["test_date"]].reset_index(drop=True)
    train = train.assign(cv_fold=d1_reader.folds(train))
    folds = []
    for f in range(5):
        va = np.flatnonzero(train.cv_fold.to_numpy() == f)
        tr = np.flatnonzero(train.cv_fold.to_numpy() != f)
        folds.append((tr, va))
    x, y = d1_reader.arrays(train)
    tx, ty = d1_reader.arrays(test)
    base = Base("D1", x, y, train.recording.to_numpy(), folds, "recording", tx, ty,
                test.recording.to_numpy(), train, test)
    return base, inventory


def load_d2(directory):
    readings, meta = d2.load(Path(directory))
    clean, report = d2.clean(readings, meta)
    frame = d2.windows(clean, meta)
    train, test = d2.split(frame, meta, "spatial")
    folds = d2.group_folds(train)
    x, y = d2.arrays(train)
    tx, ty = d2.arrays(test)
    base = Base("D2", x, y, train.recording.to_numpy(), folds, "window", tx, ty,
                test.recording.to_numpy(), train, test, frame, meta)
    return base, report


# --------------------------------------------------------------------------- métricas


def errors(actual, predicted):
    return np.linalg.norm(np.asarray(actual) - np.asarray(predicted), axis=1)


def score(err, groups, weight):
    """Erro agregado: média por gravação (D1) ou por janela (D2)."""
    if weight == "recording":
        return float(pd.Series(err).groupby(np.asarray(groups)).mean().mean())
    return float(np.mean(err))


def summary(actual, predicted, groups=None):
    e = errors(actual, predicted)
    out = {
        "mean_m": float(e.mean()),
        "median_m": float(np.median(e)),
        "p90_m": float(np.quantile(e, 0.9)),
        "within_1m": float(np.mean(e <= 1)),
        "within_2m": float(np.mean(e <= 2)),
        "n": int(len(e)),
    }
    if groups is not None:
        out["macro_m"] = float(pd.Series(e).groupby(np.asarray(groups)).mean().mean())
    return out


# --------------------------------------------------------------------------- validação cruzada


def fit_and_predict(name, base_name, params, x_train, y_train, *xs):
    """Ajusta e prevê; o k-NN roda com KNN_OMP_THREADS threads OpenMP (desempate)."""
    threads = KNN_OMP_THREADS if name == "knn" else 1
    with threadpool_limits(limits=threads, user_api="openmp"), warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        model = make(name, base_name, **params).fit(x_train, y_train)
        return [model.predict(x) for x in xs]


def _fold_task(base, name, params, f):
    tr, va = base.folds[f]
    pred_va, pred_tr = fit_and_predict(name, base.name, params, base.x[tr], base.y[tr],
                                       base.x[va], base.x[tr])
    return f, pred_va, errors(base.y[tr], pred_tr)


def _aggregate(base, results):
    """Escores por fold (validação e treino), CV agregada, DP e EP entre folds."""
    oof = np.empty_like(base.y)
    val, trn = [], []
    for f, pred_va, err_tr in sorted(results, key=lambda r: r[0]):
        tr, va = base.folds[f]
        oof[va] = pred_va
        val.append(score(errors(base.y[va], pred_va), base.groups[va], base.weight))
        trn.append(score(err_tr, base.groups[tr], base.weight))
    val, trn = np.array(val), np.array(trn)
    pooled = score(errors(base.y, oof), base.groups, base.weight)
    # D1: a CV do protocolo é a média por gravação de todas as previsões fora do fold.
    # D2: a média dos folds (convenção do scikit-learn, como no treino-d2); com 20 janelas
    # por posição e 8 posições por fold, as duas coincidem.
    cv = pooled if base.weight == "recording" else float(val.mean())
    return {
        "cv_m": cv,
        "fold_mean_m": float(val.mean()),
        "fold_sd_m": float(val.std()),                        # DP populacional (tabelas)
        "se_m": float(val.std(ddof=1) / np.sqrt(len(val))),    # EP da regra de 1 EP
        "train_m": float(trn.mean()),
        "train_sd_m": float(trn.std()),
        "fold_m": val.tolist(),
        "oof": oof,
    }


def cross_validate(base, name, params):
    results = [_fold_task(base, name, params, f) for f in range(len(base.folds))]
    return _aggregate(base, results)


def sweep(base, name, grid, n_jobs=N_JOBS):
    """Curva de validação: avalia cada configuração de ``grid`` (lista de dicts) nos folds."""
    tasks = [(i, f) for i in range(len(grid)) for f in range(len(base.folds))]
    out = Parallel(n_jobs=n_jobs)(
        delayed(_fold_task)(base, name, grid[i], f) for i, f in tasks
    )
    rows = []
    for i, params in enumerate(grid):
        res = [r for (j, _), r in zip(tasks, out) if j == i]
        agg = _aggregate(base, res)
        agg.pop("oof")
        rows.append({**params, **agg})
    return pd.DataFrame(rows)


def _ada_task(base, params, stages, f):
    tr, va = base.folds[f]
    model = make("ada", base.name, n=max(stages), **params).fit(base.x[tr], base.y[tr])
    sv = model.staged_predict(base.x[va], stages)
    st = model.staged_predict(base.x[tr], stages)
    return f, sv, {s: errors(base.y[tr], p) for s, p in st.items()}


def sweep_adaboost(base, settings, stages, n_jobs=N_JOBS):
    """Curvas do AdaBoost: um ajuste com o maior número de estimadores por (fold, ajuste)."""
    tasks = [(i, f) for i in range(len(settings)) for f in range(len(base.folds))]
    out = Parallel(n_jobs=n_jobs)(
        delayed(_ada_task)(base, settings[i], stages, f) for i, f in tasks
    )
    rows = []
    for i, params in enumerate(settings):
        res = [r for (j, _), r in zip(tasks, out) if j == i]
        for s in stages:
            agg = _aggregate(base, [(f, sv[s], st[s]) for f, sv, st in res])
            agg.pop("oof")
            rows.append({**params, "n": s, **agg})
    return pd.DataFrame(rows)


def one_se(curve, value, simpler):
    """Mínimo e "cotovelo" pela regra de 1 EP.

    ``simpler`` ordena as configurações da mais simples para a mais complexa (lista de
    valores de ``value``). Devolve (valor do mínimo, valor escolhido pela regra de 1 EP).
    """
    c = curve.set_index(value)
    best = c.cv_m.idxmin()
    limit = c.cv_m[best] + c.se_m[best]
    for v in simpler:
        if v in c.index and c.cv_m[v] <= limit:
            return best, v
    return best, best


# --------------------------------------------------------------------------- avaliação final


def fit_predict(base_name, name, params, x_train, y_train, x_test):
    return fit_and_predict(name, base_name, params, x_train, y_train, x_test)[0]


def _logo_task(base_name, name, params, x, y, tr, te):
    return te, fit_predict(base_name, name, params, x[tr], y[tr], x[te])


def leave_one_group_out(base_name, name, params, x, y, groups, n_jobs=N_JOBS):
    """Previsões de leave-one-group-out (LORO/LOPO) com hiperparâmetros fixos."""
    groups = np.asarray(groups)
    uniq = np.array(sorted(set(groups)))
    splits = [(np.flatnonzero(groups != g), np.flatnonzero(groups == g)) for g in uniq]
    out = Parallel(n_jobs=n_jobs)(
        delayed(_logo_task)(base_name, name, params, x, y, tr, te) for tr, te in splits
    )
    pred = np.empty_like(np.asarray(y, dtype=float))
    for te, p in out:
        pred[te] = p
    return pred


def paired_bootstrap(err_a, err_b, groups, n=10_000, seed=0, weight="window"):
    """Bootstrap pareado por grupo da diferença de erro médio (A − B).

    Reamostra grupos (gravações ou posições) com reposição; ``weight="window"`` dá a média
    por janela das janelas sorteadas, ``"group"`` a média das médias por grupo.
    """
    df = pd.DataFrame({"a": err_a, "b": err_b, "g": groups})
    agg = df.groupby("g").agg(sa=("a", "sum"), sb=("b", "sum"), n=("a", "size"),
                              ma=("a", "mean"), mb=("b", "mean"))
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(agg), size=(n, len(agg)))
    if weight == "window":
        diff = (agg.sa.to_numpy()[idx].sum(1) - agg.sb.to_numpy()[idx].sum(1)) / agg.n.to_numpy()[idx].sum(1)
        point = (agg.sa.sum() - agg.sb.sum()) / agg.n.sum()
    else:
        diff = (agg.ma.to_numpy()[idx] - agg.mb.to_numpy()[idx]).mean(1)
        point = (agg.ma - agg.mb).mean()
    lo, hi = np.quantile(diff, [0.025, 0.975])
    return {
        "diff_m": float(point), "ci_low_m": float(lo), "ci_high_m": float(hi),
        "a_better_groups": int((agg.ma < agg.mb).sum()), "groups": int(len(agg)),
        "excludes_zero": bool(lo > 0 or hi < 0),
    }


def bootstrap_mean(err, groups, n=10_000, seed=0, weight="window"):
    df = pd.DataFrame({"e": err, "g": groups})
    agg = df.groupby("g").agg(s=("e", "sum"), n=("e", "size"), m=("e", "mean"))
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(agg), size=(n, len(agg)))
    if weight == "window":
        vals = agg.s.to_numpy()[idx].sum(1) / agg.n.to_numpy()[idx].sum(1)
    else:
        vals = agg.m.to_numpy()[idx].mean(1)
    return tuple(float(v) for v in np.quantile(vals, [0.025, 0.975]))


# --------------------------------------------------------------------------- curvas de aprendizado


def _lc_task(base_name, name, params, x, y, groups, val_idx, train_pool, size, rep, seed):
    rng = np.random.default_rng([seed, size, rep])
    chosen = rng.choice(train_pool, size=size, replace=False)
    tr = np.flatnonzero(np.isin(groups, chosen))
    pv, pt = fit_and_predict(name, base_name, params, x[tr], y[tr], x[val_idx], x[tr])
    return float(errors(y[val_idx], pv).mean()), float(errors(y[tr], pt).mean())


def learning_curve_cv(base, models, sizes, reps=10, n_jobs=N_JOBS):
    """Curva de aprendizado agrupada (D2): em cada fold do GroupKFold(5) das 40 posições,
    treina com subconjuntos sorteados de ``size`` das 32 posições de treino do fold e mede
    o erro nas 8 posições de validação do fold. O holdout espacial não participa."""
    tasks = []
    for name, params in models.items():
        for f, (tr, va) in enumerate(base.folds):
            pool = np.array(sorted(set(base.groups[tr])))
            for size in sizes:
                for rep in range(reps if size < len(pool) else 1):
                    tasks.append((name, params, f, va, pool, size, rep))
    out = Parallel(n_jobs=n_jobs)(
        delayed(_lc_task)(base.name, name, params, base.x, base.y, base.groups, va, pool,
                          size, rep, SEED[base.name])
        for name, params, f, va, pool, size, rep in tasks
    )
    rows = [{"model": t[0], "fold": t[2], "positions": t[5], "rep": t[6],
             "val_m": v, "train_m": tr_} for t, (v, tr_) in zip(tasks, out)]
    df = pd.DataFrame(rows)
    per_fold = df.groupby(["model", "positions", "fold"])[["val_m", "train_m"]].mean()
    return per_fold.groupby(["model", "positions"]).agg(
        val_m=("val_m", "mean"), val_sd_m=("val_m", "std"),
        train_m=("train_m", "mean"), train_sd_m=("train_m", "std"),
    ).reset_index(), df
