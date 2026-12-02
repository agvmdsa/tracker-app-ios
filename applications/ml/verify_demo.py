"""Real HTTP + MQTT acceptance checks against the running local stack."""

import argparse
import hashlib
import json
import os
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx
import numpy as np
import pandas as pd

from ml_demo.config import ASSETS, FEATURES, ROOT, local_host
from ml_demo.producer import fixture, publish


def until(function, timeout=45, predicate=bool):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = function()
        if predicate(value):
            return value
        time.sleep(0.25)
    raise TimeoutError("Local state did not reach the expected condition")


def verify(base, out):
    local_host(urlparse(base).hostname)
    out.mkdir(parents=True, exist_ok=False)
    with httpx.Client(
        base_url=base,
        headers={"X-API-Key": "local-lab-key"},
        timeout=60,
        trust_env=False,
    ) as client:
        health = client.get("/ml/health").raise_for_status().json()
        if health["database"] == "postgresql" and not health.get(
            "model_source_uri", ""
        ).startswith("runs:/"):
            raise AssertionError(
                "Compose API did not load the package from its local MLflow server"
            )
        fixture_path = ASSETS / "parity_fixture.csv"
        manifest = json.loads((ASSETS / "parity_fixture.json").read_text())
        if (
            hashlib.sha256(fixture_path.read_bytes()).hexdigest()
            != manifest["fixture_sha256"]
        ):
            raise AssertionError("Derived parity fixture hash mismatch")
        heldout = pd.read_csv(fixture_path)
        response = (
            client.post(
                "/ml/predict", json={"rows": heldout[FEATURES].to_dict("records")}
            )
            .raise_for_status()
            .json()
        )
        actual = np.array([[r["x_m"], r["y_m"]] for r in response["predictions"]])
        expected = heldout[["expected_x_m", "expected_y_m"]].to_numpy()
        np.testing.assert_allclose(actual, expected, rtol=1e-12, atol=1e-12)
        invalid = client.post(
            "/ml/predict", json={"rows": [{**{b: -70 for b in FEATURES}, "x": 0}]}
        )
        if invalid.status_code != 422:
            raise AssertionError("Invalid feature payload was not refused")
        stamp = hashlib.sha256(str(out.resolve()).encode()).hexdigest()[:8]
        mqtt_record = "proof-mqtt-" + stamp
        before = client.get("/ml/metrics").json()
        mqtt_receipt = publish(mqtt_record, auto_process=True, invalid=True)
        rows = until(
            lambda: client.get(
                "/ml/predictions", params={"recordingID": mqtt_record}
            ).json(),
            predicate=lambda r: len(r) == 3,
        )
        after = until(
            lambda: client.get("/ml/metrics").json(),
            predicate=lambda m: m["dead_letters"] >= before["dead_letters"] + 1,
        )
        if after["events_by_recording"][mqtt_record] != 25:
            raise AssertionError("Repeated application event was not idempotent")
        for row in rows:
            direct = client.post(
                "/ml/predict", json={"rows": [row["features"]]}
            ).json()["predictions"][0]
            np.testing.assert_allclose(
                [row["x_m"], row["y_m"]],
                [direct["x_m"], direct["y_m"]],
                rtol=1e-12,
                atol=1e-12,
            )
        # A fixture derived from one known window: not a new physical collection.
        known = heldout.loc[(heldout[FEATURES] != -105).all(axis=1)].iloc[0]
        fixture_record = "proof-derived-" + stamp
        derived = fixture(
            fixture_record, source="derived_fixture", medians=known[FEATURES].to_list()
        )
        client.post("/ml/readings", json=derived).raise_for_status()
        derived_rows = client.get(
            "/ml/predictions", params={"recordingID": fixture_record}
        ).json()
        known_prediction = client.post(
            "/ml/predict", json={"rows": [known[FEATURES].to_dict()]}
        ).json()["predictions"][0]
        if len(derived_rows) != 3:
            raise AssertionError("Derived fixture did not yield three windows")
        for row in derived_rows:
            np.testing.assert_allclose(
                [row["features"][b] for b in FEATURES], known[FEATURES].to_numpy(float)
            )
            np.testing.assert_allclose(
                [row["x_m"], row["y_m"]],
                [known_prediction["x_m"], known_prediction["y_m"]],
                atol=1e-12,
            )
        # Leave a distinct persisted recording pending for the actual Airflow DAG.
        batch_record = "proof-airflow-" + stamp
        publish(batch_record, auto_process=False, invalid=False)
        until(
            lambda: (
                client.get("/ml/metrics")
                .json()["events_by_recording"]
                .get(batch_record)
                == 25
            )
        )
        if client.get("/ml/predictions", params={"recordingID": batch_record}).json():
            raise AssertionError("Batch-only recording was processed before the DAG")
        artifact = {
            "status": "passed",
            "api_url": base,
            "database": health["database"],
            "model_id": health["model_id"],
            "model_source_uri": health.get("model_source_uri"),
            "api_parity_rows": len(heldout),
            "maximum_coordinate_difference_m": float(np.max(np.abs(actual - expected))),
            "invalid_payload_http_status": invalid.status_code,
            "mqtt": mqtt_receipt,
            "mqtt_predictions": len(rows),
            "persisted_unique_mqtt_events": after["events_by_recording"][mqtt_record],
            "mqtt_invalid_message_persisted": True,
            "derived_fixture_recording": fixture_record,
            "derived_fixture_window_parity": True,
            "airflow_pending_recording": batch_record,
            "airflow_pending_events": 25,
            "airflow_predicted_before_dag": 0,
            "raw_data_copied": False,
            "scope": health["scope"],
        }
        (out / "verification-before-airflow.json").write_text(
            json.dumps(artifact, indent=2), encoding="utf-8"
        )
        (out / "mqtt-predictions.json").write_text(
            json.dumps(rows, indent=2), encoding="utf-8"
        )
        (out / "derived-fixture-predictions.json").write_text(
            json.dumps(derived_rows, indent=2), encoding="utf-8"
        )
        (out / "dashboard-response.html").write_text(
            client.get("/ml/dashboard").raise_for_status().text, encoding="utf-8"
        )
        print(json.dumps(artifact), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-url", default="http://127.0.0.1:" + os.environ.get("API_PORT", "28000"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    verify(args.api_url, args.out)
