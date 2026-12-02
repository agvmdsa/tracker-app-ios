import hashlib
import json
import numbers
import os
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse

import numpy as np
import pandas as pd

from ml_demo.config import ASSETS, CONTRACT, FEATURES, PROVENANCE, local_host


def verify_package(directory, expected_files):
    directory = Path(directory)
    for name, expected in expected_files.items():
        relative = PurePosixPath(name)
        if "\\" in name or relative.is_absolute() or ".." in relative.parts:
            raise RuntimeError("Invalid portable artifact path")
        actual = hashlib.sha256((directory / relative).read_bytes()).hexdigest()
        if actual != expected:
            raise RuntimeError(f"Model package hash mismatch: {name}")


class Predictor:
    def __init__(self):
        import mlflow

        verify_package(ASSETS / "model", PROVENANCE["model_files_sha256"])
        reference = os.environ.get("MODEL_URI_FILE")
        model_uri = str(ASSETS / "model")
        if reference:
            uri = os.environ["LOCAL_MLFLOW_URI"]
            local_host(urlparse(uri).hostname)
            mlflow.set_tracking_uri(uri)
            mlflow.set_registry_uri(uri)
            model_uri = json.loads(Path(reference).read_text())["model_uri"]
            if not model_uri.startswith("runs:/"):
                raise ValueError("Only this demo's local MLflow run package is allowed")
        package = (
            Path(mlflow.artifacts.download_artifacts(artifact_uri=model_uri))
            if reference
            else ASSETS / "model"
        )
        verify_package(package, PROVENANCE["model_files_sha256"])
        self.model = mlflow.pyfunc.load_model(str(package))
        self.model_id = PROVENANCE["model_id"]
        self.source_uri = model_uri

    def predict(self, rows):
        frame = pd.DataFrame(rows)
        if (
            frame.empty
            or not frame.columns.is_unique
            or set(frame.columns) != set(FEATURES)
        ):
            raise ValueError(
                "Exactly the four uniquely named RSSI columns are required"
            )
        array = frame[FEATURES].to_numpy()
        if any(
            not isinstance(v, numbers.Real) or isinstance(v, (bool, np.bool_))
            for v in array.flat
        ):
            raise ValueError("RSSI values must be numbers, not strings or booleans")
        array = array.astype(float)
        low, high = CONTRACT["numeric_range_inclusive"]
        if not np.isfinite(array).all() or ((array < low) | (array > high)).any():
            raise ValueError("RSSI is outside the finite input contract")
        output = self.model.predict(pd.DataFrame(array, columns=FEATURES))
        if (
            output.columns.tolist() != CONTRACT["output_columns"]
            or output.shape != (len(frame), 2)
            or not np.isfinite(output.to_numpy()).all()
        ):
            raise RuntimeError("Invalid model output")
        return output.to_dict("records")
