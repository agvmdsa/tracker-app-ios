"""Reproduce the grouped model search and the retrospective static D1 comparison."""

import os
from importlib.metadata import version
from threading import Lock
from urllib.parse import urlparse

import numpy as np
import pandas as pd
from sklearn.dummy import DummyRegressor
from sklearn.linear_model import Ridge
from sklearn.neighbors import KNeighborsRegressor
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeRegressor

from ml_demo import d1_reader

GRIDS = {
    "knn": [{"k": k} for k in (3, 5, 11, 21)],
    "cart": [{"depth": d, "leaf": n} for d, n in ((4, 5), (8, 5), (8, 20))],
    "random_forest": [{"depth": 10, "leaf": n, "trees": 48} for n in (5, 20)],
    "ridge": [{"alpha": alpha} for alpha in (0.1, 10.0, 100.0)],
}
EXPERIMENTS = {
    "baseline": "BluePoint D1 - Baseline",
    "grid_search": "BluePoint D1 - Busca de hiperparâmetros",
    "comparison": "BluePoint D1 - Comparação de modelos",
}
REPORT_VERSION = "2"
_EXPERIMENT_LOCK = Lock()


def estimator(name, params):
    if name == "center":
        return DummyRegressor(strategy="mean")
    if name == "knn":
        return KNeighborsRegressor(n_neighbors=params["k"], algorithm="brute", n_jobs=1)
    if name == "cart":
        return DecisionTreeRegressor(
            max_depth=params["depth"],
            min_samples_leaf=params["leaf"],
            random_state=d1_reader.REFERENCE["seed"],
        )
    if name == "random_forest":
        return d1_reader.make_forest(params)
    if name == "ridge":
        return make_pipeline(
            StandardScaler(), Ridge(alpha=params["alpha"], solver="svd")
        )
    raise ValueError(f"Unknown model: {name}")


def metrics(frame, actual, predicted):
    residuals = predicted - actual
    errors = np.linalg.norm(residuals, axis=1)
    recording_means = pd.Series(errors).groupby(frame.recording.to_numpy()).mean()
    return {
        "mean_m": float(errors.mean()),
        "rmse_m": float(np.sqrt(np.mean(errors**2))),
        "bias_x_m": float(residuals[:, 0].mean()),
        "bias_y_m": float(residuals[:, 1].mean()),
        "median_m": float(np.median(errors)),
        "p90_m": float(np.quantile(errors, 0.9)),
        "within_1m": float(np.mean(errors <= 1)),
        "macro_recording_mean_m": float(recording_means.mean()),
    }


def grouped_scores(train, x, y, name, params):
    predictions = np.empty_like(y)
    fold_scores = []
    for fold in range(5):
        validation = train.cv_fold.to_numpy() == fold
        model = estimator(name, params).fit(x[~validation], y[~validation])
        predictions[validation] = model.predict(x[validation])
        score = metrics(train.loc[validation], y[validation], predictions[validation])
        fold_scores.append(score["macro_recording_mean_m"])
    return {
        "fold_m": fold_scores,
        "std_fold_m": float(np.std(fold_scores)),
        "selection_m": metrics(train, y, predictions)["macro_recording_mean_m"],
    }


def analyze(train, holdout):
    """Select within each family on train folds, then score the untouched holdout."""
    if (
        set(train.cv_fold) != set(range(5))
        or train.groupby("recording").cv_fold.nunique().ne(1).any()
        or set(train.recording) & set(holdout.recording)
    ):
        raise ValueError(
            "Five recording-disjoint train folds and a separate holdout are required"
        )

    x, y = d1_reader.arrays(train)
    test_x, test_y = d1_reader.arrays(holdout)
    baseline = grouped_scores(train, x, y, "center", {})
    selected = {"center": {"params": {}, **baseline}}
    candidates = []
    for name, grid in GRIDS.items():
        family = [
            {
                "model": name,
                "params": params,
                **grouped_scores(train, x, y, name, params),
            }
            for params in grid
        ]
        selected[name] = min(family, key=lambda row: row["selection_m"])
        candidates.extend(family)

    models, fitted = {}, {}
    for name, choice in selected.items():
        model = fitted[name] = estimator(name, choice["params"]).fit(x, y)
        train_scores = metrics(train, y, model.predict(x))
        models[name] = {
            "params": choice["params"],
            "cv_m": choice["selection_m"],
            "cv_std_fold_m": choice["std_fold_m"],
            "train_mean_m": train_scores["mean_m"],
            "train_macro_recording_mean_m": train_scores["macro_recording_mean_m"],
            "holdout": metrics(holdout, test_y, model.predict(test_x)),
        }
    return {
        "scope": d1_reader.REFERENCE["scope"],
        "train_windows": len(train),
        "holdout_windows": len(holdout),
        "holdout_used_for_selection": False,
        "candidates": candidates,
        "models": models,
    }, fitted


def evaluation_figure(holdout, fitted):
    """Plot aggregate holdout errors and signed residuals without row identifiers."""
    from matplotlib.figure import Figure

    features, actual = d1_reader.arrays(holdout)
    residuals = {name: model.predict(features) - actual for name, model in fitted.items()}
    bound = max(float(np.max(np.abs(values))) for values in residuals.values()) or 1.0
    bins = np.linspace(-bound, bound, 25)
    figure = Figure(figsize=(12, 4), layout="constrained")
    error_ax, x_ax, y_ax = figure.subplots(1, 3)
    for index, (name, values) in enumerate(residuals.items()):
        color = f"C{index}"
        errors = np.sort(np.linalg.norm(values, axis=1))
        error_ax.step(
            np.r_[0, errors], np.arange(len(errors) + 1) / len(errors),
            where="post", label=name, color=color,
        )
        for axis, column in ((x_ax, 0), (y_ax, 1)):
            axis.hist(
                values[:, column], bins=bins, histtype="step",
                weights=np.full(len(values), 1 / len(values)), color=color,
            )
    error_ax.set(xlabel="Erro euclidiano (m)", ylabel="Fração acumulada")
    error_ax.legend()
    for axis, label in ((x_ax, "x"), (y_ax, "y")):
        axis.axvline(0, color="gray", linestyle=":")
        axis.set(xlabel=f"Resíduo {label}: previsto − real (m)", ylabel="Fração por faixa")
    return figure


def record_experiments(identifier):
    # The local API has one worker. A retried request waits for its first run.
    with _EXPERIMENT_LOCK:
        return _record_experiments(identifier)


def _record_experiments(identifier):
    from ml_demo.config import local_host

    # isort: split
    import mlflow
    from mlflow.models import infer_signature
    from mlflow.tracking import MlflowClient

    from ml_demo.training_data import (
        dataset_path,
        differential,
        load_prepared,
        sha,
        shared_reader,
        write_readiness,
    )

    reader, _, output = shared_reader()
    directory = dataset_path(output, identifier)
    _, train, holdout = load_prepared(directory, reader)
    differential(train, holdout)
    manifest_sha = sha(directory / "manifest.json")
    uri = os.environ.get("LOCAL_MLFLOW_URI", "http://127.0.0.1:25000")
    local_host(urlparse(uri).hostname)
    mlflow.set_tracking_uri(uri)
    client = MlflowClient(tracking_uri=uri)
    experiments = {
        kind: mlflow.set_experiment(name) for kind, name in EXPERIMENTS.items()
    }
    finished = {
        (run.info.experiment_id, run.data.tags.get("case")): run
        for run in client.search_runs(
            [exp.experiment_id for exp in experiments.values()],
            filter_string=(
                f"tags.dataset_id = '{identifier}' and tags.manifest_sha256 = '{manifest_sha}' "
                f"and tags.report_version = '{REPORT_VERSION}' "
                "and attributes.status = 'FINISHED'"
            ),
        )
    }
    report, fitted = analyze(train, holdout)
    run_ids = {kind: [] for kind in EXPERIMENTS}

    def log(kind, name, params, scores):
        experiment_id = experiments[kind].experiment_id
        previous = finished.get((experiment_id, name))
        if previous is not None:
            run_ids[kind].append(previous.info.run_id)
            return
        with mlflow.start_run(
            experiment_id=experiment_id,
            run_name=name,
            tags={
                "case": name,
                "dataset_id": identifier,
                "manifest_sha256": manifest_sha,
                "scope": report["scope"],
                "stage": kind,
                "report_version": REPORT_VERSION,
            },
        ) as run:
            mlflow.log_params(params)
            mlflow.log_metrics(scores)
            if kind in {"baseline", "comparison"}:
                model = fitted[name]
                example = np.array([[-65.0, -72.0, -79.0, -82.0]])
                saved = mlflow.sklearn.log_model(
                    model,
                    name="model",
                    serialization_format="skops",
                    # CART and RF trees are fitted by this run, exclusively from validated D1.
                    skops_trusted_types=["sklearn.tree._tree.Tree"]
                    if name in {"cart", "random_forest"}
                    else None,
                    signature=infer_signature(example, model.predict(example)),
                    pip_requirements=[
                        f"{pkg}=={version(pkg)}"
                        for pkg in ("mlflow", "numpy", "scikit-learn", "skops")
                    ],
                )
                mlflow.set_tag("model_uri", saved.model_uri)
            if name == "random_forest":
                mlflow.log_dict(report, "comparison.json")
                mlflow.log_figure(evaluation_figure(holdout, fitted), "evaluation.png")
            run_ids[kind].append(run.info.run_id)

    for index, candidate in enumerate(report["candidates"], 1):
        log(
            "grid_search",
            f"{candidate['model']}-{index:02d}",
            candidate["params"],
            {
                "selection_m": candidate["selection_m"],
                "std_fold_m": candidate["std_fold_m"],
                **{
                    f"fold_{i}_m": score
                    for i, score in enumerate(candidate["fold_m"], 1)
                },
            },
        )
    for name, row in report["models"].items():
        log(
            "baseline" if name == "center" else "comparison",
            name,
            {
                **({"strategy": "mean"} if name == "center" else row["params"]),
                "train_windows": report["train_windows"],
                "holdout_windows": report["holdout_windows"],
                "holdout_used_for_selection": False,
            },
            {
                "cv_m": row["cv_m"],
                "cv_std_fold_m": row["cv_std_fold_m"],
                "train_mean_m": row["train_mean_m"],
                "train_macro_recording_mean_m": row["train_macro_recording_mean_m"],
                **{
                    f"holdout_{metric}": value
                    for metric, value in row["holdout"].items()
                },
            },
        )
    return write_readiness(
        directory,
        {
            **report,
            "dataset_id": identifier,
            "manifest_sha256": manifest_sha,
            "experiments": EXPERIMENTS,
            "report_version": REPORT_VERSION,
            "run_ids": run_ids,
            "serving_updated": False,
        },
        name="experiments.json",
    )
