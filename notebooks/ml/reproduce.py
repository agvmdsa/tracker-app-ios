"""Execute the BluePoint notebooks with the project interpreter."""

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

try:
    import nbformat
    from nbclient import NotebookClient
except ImportError as exc:
    raise SystemExit("Ambiente incompleto: instale notebooks/ml/requirements.txt "
                     f"no Python selecionado; falta {exc.name}.") from exc

NOTEBOOKS = {
    "resultados": ("avaliacao-trackerapp-coletas-validadas.ipynb", 6),
    "eda": ("eda-d1.ipynb", 6),
    "treino": ("treino-d1.ipynb", 2),
    "xai": ("explicabilidade-d1.ipynb", 6),
    "eda-d2": ("eda-d2.ipynb", 8),
    "treino-d2": ("treino-d2.ipynb", 7),
    "extras-d2": ("experimentos-extras-d2.ipynb", 4),  # 3 sem a D1 (comparação entre aparelhos)
    "filtros-d2": ("filtros-temporais-d2.ipynb", 3),
    "curvas": ("curvas-validacao.ipynb", 2),
    "filtros-d1": ("filtros-temporais-d1.ipynb", 1),
}
TIMEOUT = {"treino-d2": 1800, "extras-d2": 1800, "filtros-d2": 1800, "curvas": 3600, "filtros-d1": 3600}

def validate_inputs(root):
    try:
        import numpy as np
        import pandas as pd
    except ImportError as exc:
        raise SystemExit("Ambiente incompleto: instale notebooks/ml/requirements.txt "
                         f"no Python selecionado; falta {exc.name}.") from exc

    manifest = json.loads((root / "data/provenance.json").read_text(encoding="utf-8"))
    for name, digest in manifest["data_sha256"].items():
        if hashlib.sha256((root / "data" / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Dados derivados alterados: {name}")
    metrics = pd.read_csv(root / "data/metrics.csv")
    predictions = pd.read_csv(root / "data/predictions.csv")
    assert len(metrics) == 18
    fixed = predictions.loc[predictions.scenario == "fixed_unchanged"]
    walking = predictions.loc[predictions.scenario == "walk_valid54"]
    assert len(fixed) == 551 and set(fixed.model) == {"random_forest"}
    assert fixed.recording.nunique() == 26
    assert walking.recording.nunique() == 6
    assert walking.groupby("model").size().eq(54).all()
    assert walking.groupby(["model", "recording"]).size().eq(9).all()
    np.testing.assert_allclose(
        np.hypot(predictions.pred_x - predictions.x, predictions.pred_y - predictions.y),
        predictions.error_m, atol=1e-12, rtol=1e-12,
    )
    for (scenario, model), rows in predictions.groupby(["scenario", "model"]):
        row = metrics.loc[(metrics.scenario == scenario) & (metrics.model == model)].iloc[0]
        np.testing.assert_allclose(
            [rows.error_m.mean(), rows.error_m.median(), rows.error_m.quantile(.9),
             (rows.error_m <= 1).mean(), rows.groupby("recording").error_m.mean().mean()],
            row[["mean_m", "median_m", "p90_m", "within_1m", "macro_recording_mean_m"]].astype(float),
            atol=1e-12, rtol=1e-12,
        )
    return {"metric_rows": len(metrics), "static_rf_predictions": len(fixed),
            "walking_routes": walking.recording.nunique(), "walking_marks_per_model": 54}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--notebook", choices=NOTEBOOKS, default="resultados")
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    if args.notebook == "resultados" and not (root / "data/provenance.json").is_file():
        parser.error("Dados ausentes: mantenha notebooks/ml/data ao lado do notebook e deste executor.")
    result = validate_inputs(root) if args.notebook == "resultados" else {}
    name, expected_images = NOTEBOOKS[args.notebook]
    notebook_path = root / name
    notebook = nbformat.read(notebook_path, as_version=4)
    nbformat.validate(notebook)
    if not args.check_only:
        if sys.platform == "win32":
            # pyzmq needs add_reader; avoid Proactor's extra selector thread at shutdown.
            import asyncio
            asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
        with tempfile.TemporaryDirectory(prefix="trackerapp-notebook-") as temporary:
            temp = Path(temporary)
            kernel = temp / "kernels/trackerapp-local"
            kernel.mkdir(parents=True)
            (kernel / "kernel.json").write_text(json.dumps({
                "argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
                "display_name": "TrackerApp local", "language": "python",
            }), encoding="utf-8")
            previous = {name: os.environ.get(name) for name in (
                "JUPYTER_PATH", "IPYTHONDIR", "JUPYTER_RUNTIME_DIR")}
            try:
                os.environ.update(JUPYTER_PATH=str(temp), IPYTHONDIR=str(temp / "ipython"),
                                  JUPYTER_RUNTIME_DIR=str(temp / "runtime"))
                NotebookClient(notebook, timeout=TIMEOUT.get(args.notebook, 180), kernel_name="trackerapp-local",
                               resources={"metadata": {"path": str(root)}}).execute()
            finally:
                for name, value in previous.items():
                    if value is None:
                        os.environ.pop(name, None)
                    else:
                        os.environ[name] = value
        # Temporary execution kernel is never saved as the notebook's kernel.
        notebook.metadata.kernelspec = {"name": "python3", "language": "python",
                                        "display_name": "Python 3"}
    outputs = [output for cell in notebook.cells if cell.cell_type == "code"
               for output in cell.outputs]
    images = sum("image/png" in output.get("data", {}) for output in outputs)
    errors = sum(output.output_type == "error" for output in outputs)
    assert images == expected_images and errors == 0, (images, errors)
    if args.notebook == "resultados":
        assert not re.search(r"Diego|reuni[aã]o|[A-Za-z]:[\\/]|202611\d{2}-\d{6}|t_end_ms|device_id",
                             nbformat.writes(notebook), re.IGNORECASE)
    else:
        rendered_text = "\n".join(
            output.get("text", "") + output.get("data", {}).get("text/plain", "")
            for output in outputs
        )
        assert not re.search(r"[A-Za-z]:[\\/]|2026(11|12)\d{2}-\d{6}", rendered_text)
    assert notebook.metadata.kernelspec.name == "python3"
    for cell in notebook.cells:
        # Execution timing is local QA metadata, not part of the public result.
        cell.metadata.pop("execution", None)
    serialized = nbformat.writes(notebook)
    if not args.check_only:
        # Keep the previous executed copy intact if execution or validation failed.
        with tempfile.NamedTemporaryFile(dir=root, suffix=".ipynb", delete=False) as pending:
            pending.write(serialized.encode("utf-8"))
            pending_path = Path(pending.name)
        try:
            pending_path.replace(notebook_path)
        finally:
            pending_path.unlink(missing_ok=True)
    result.update(status="passed", image_outputs=images, errors=errors,
                  notebook_sha256=hashlib.sha256(notebook_path.read_bytes()).hexdigest(),
                  executed=not args.check_only)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
