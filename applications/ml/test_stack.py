"""Tests of the API boundary, original contracts, and causal persisted window flow."""

import hashlib
import importlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent
ASSETS = Path(os.environ.get("ML_ASSETS_DIR", ROOT / ".local/bootstrap/serving"))


class ArtifactTests(unittest.TestCase):
    def test_fresh_process_import_initializes_repository_api_paths(self):
        result = subprocess.run(
            [sys.executable, "-c", "import ml_demo.api"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_portable_manifest_and_static_reference(self):
        provenance = json.loads((ASSETS / "provenance.json").read_text())
        self.assertTrue(
            all(
                "\\" not in name
                and "__pycache__" not in name
                and not name.endswith(".pyc")
                for name in provenance["model_files_sha256"]
            )
        )
        self.assertTrue(
            all(
                row["scenario"] == "fixed" for row in provenance["evaluation_reference"]
            )
        )

    def test_served_model_has_only_its_own_static_reference(self):
        provenance = json.loads((ASSETS / "provenance.json").read_text())
        self.assertEqual(
            [r["scenario"] for r in provenance["evaluation_reference"]], ["fixed"]
        )

    def test_stale_readiness_is_removed(self):
        from ml_demo.lifecycle import clear_ready

        with tempfile.TemporaryDirectory(prefix="mqtt-ready-") as directory:
            marker = Path(directory) / "ready"
            marker.write_text("stale")
            clear_ready(marker)
            self.assertFalse(marker.exists())

    def test_actual_package_hash_is_checked_before_loading(self):
        from ml_demo.predictor import verify_package

        with tempfile.TemporaryDirectory(prefix="model-hash-") as directory:
            root = Path(directory)
            (root / "code").mkdir()
            file = root / "code/inference.py"
            file.write_text("known package")
            expected = {
                "code/inference.py": hashlib.sha256(file.read_bytes()).hexdigest()
            }
            verify_package(root, expected)
            file.write_text("altered package")
            with self.assertRaises(RuntimeError):
                verify_package(root, expected)


class StackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="trackerapp-api-test-")
        database = os.environ.get(
            "TEST_DATABASE_URL",
            "sqlite:///" + (Path(cls.temp.name) / "test.sqlite").as_posix(),
        )
        cls.schema_engine = None
        if database.startswith("postgresql"):
            from sqlalchemy import create_engine, text
            from sqlalchemy.engine import make_url

            url = make_url(database)
            if url.host not in {"localhost", "127.0.0.1"} or not url.database.endswith(
                "_test"
            ):
                raise ValueError("Use only a local dedicated *_test database")
            cls.schema = "unit_" + uuid.uuid4().hex
            cls.schema_engine = create_engine(url)
            with cls.schema_engine.begin() as db:
                db.execute(text(f'CREATE SCHEMA "{cls.schema}"'))
            database = url.update_query_dict(
                {"options": "-csearch_path=" + cls.schema}
            ).render_as_string(hide_password=False)
        os.environ["DATABASE_URL"] = database
        os.environ["API_KEY"] = "local-lab-key"
        os.environ["MQTT_HOST"] = ""
        cls.api = importlib.import_module("ml_demo.api")
        cls.client_context = TestClient(cls.api.app)
        cls.client = cls.client_context.__enter__()
        cls.headers = {"X-API-Key": "local-lab-key"}
        cls.features = json.loads((ASSETS / "input_contract.json").read_text())[
            "feature_order"
        ]

    @classmethod
    def tearDownClass(cls):
        cls.client_context.__exit__(None, None, None)
        cls.api.engine.dispose()
        if cls.schema_engine is not None:
            from sqlalchemy import text

            with cls.schema_engine.begin() as db:
                db.execute(text(f'DROP SCHEMA "{cls.schema}" CASCADE'))
            cls.schema_engine.dispose()
        cls.temp.cleanup()

    def event(
        self, recording="unit-flow", beacon="00000000", t=100, rssi=-70, suffix=""
    ):
        start = datetime(2026, 12, 1, tzinfo=timezone.utc)
        return {
            "eventID": f"{recording}-{beacon}-{t}{suffix}",
            "recordingID": recording,
            "observerID": "LAB-UNIT",
            "anchorID": beacon,
            "rssi": rssi,
            "t_ms": t,
            "started_t_ms": 0,
            "startedTimestampMs": int(start.timestamp() * 1000),
            "seenAt": (start + timedelta(milliseconds=t)).isoformat(),
            "source": "synthetic",
        }

    def test_api_parity_all_551_known_vectors(self):
        fixed = pd.read_csv(ASSETS / "parity_fixture.csv")
        response = self.client.post(
            "/ml/predict",
            headers=self.headers,
            json={"rows": fixed[self.features].to_dict("records")},
        )
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        expected = fixed[["expected_x_m", "expected_y_m"]].to_numpy()
        np.testing.assert_allclose(
            [[r["x_m"], r["y_m"]] for r in result["predictions"]],
            expected,
            atol=1e-12,
            rtol=1e-12,
        )
        self.assertEqual(len(result["predictions"]), 551)
        self.assertIn("static", result["scope"])

    def test_invalid_input_and_authentication(self):
        valid = {"rows": [{b: -70 for b in self.features}]}
        self.assertEqual(self.client.post("/ml/predict", json=valid).status_code, 401)
        for change in [{"x": 2}, {"00000000": "-70"}, {"00000000": 0}]:
            row = {**valid["rows"][0], **change}
            self.assertEqual(
                self.client.post(
                    "/ml/predict", headers=self.headers, json={"rows": [row]}
                ).status_code,
                422,
            )
        event = self.event(recording="bad-clock")
        event["seenAt"] = "2026-12-01T12:00:00"
        self.assertEqual(
            self.client.post(
                "/ml/readings", headers=self.headers, json=[event]
            ).status_code,
            422,
        )
        event = self.event(recording="bad-beacon", beacon="UNKNOWN1")
        self.assertEqual(
            self.client.post(
                "/ml/readings", headers=self.headers, json=[event]
            ).status_code,
            422,
        )

    def test_original_endpoints_still_accept_original_payloads(self):
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})
        sighting = {
            "observerID": "LEGACY-TEST",
            "anchorID": "9F3C1A01",
            "rssi": -70,
            "seenAt": "2026-12-01T00:00:00Z",
        }
        self.assertEqual(
            self.client.post(
                "/sightings", headers=self.headers, json=[sighting]
            ).status_code,
            201,
        )
        fix = {
            "observerID": "LEGACY-TEST",
            "x": 1.0,
            "y": -1.0,
            "uncertaintyMeters": 0.5,
            "recordedAt": "2026-12-01T00:00:00Z",
        }
        self.assertEqual(
            self.client.post("/fixes", headers=self.headers, json=fix).status_code, 201
        )
        self.assertTrue(
            any(
                r["observerID"] == "LEGACY-TEST"
                for r in self.client.get("/fixes/recent").json()
            )
        )
        fingerprint = {
            "nodeID": "LEGACY-TEST",
            "platform": "SIMULATED",
            "beaconID": "00000000",
            "rssi": -70,
            "session": "LAB",
            "point": "P1",
            "x": 0.0,
            "y": 0.0,
        }
        self.assertEqual(
            self.client.post(
                "/fingerprints", headers=self.headers, json=[fingerprint]
            ).status_code,
            201,
        )

    def test_nonoverlap_medians_dedup_late_boundary_and_min_beacons(self):
        events = [
            self.event(t=100, rssi=-80),
            self.event(t=200, rssi=-60),
            self.event(beacon="9F3C1A01", t=250, rssi=-74),
        ]
        response = self.client.post(
            "/ml/readings", headers=self.headers, json=events + [events[0]]
        )
        self.assertEqual(response.status_code, 201, response.text)
        self.assertEqual(response.json()["inserted"], 3)
        self.assertEqual(response.json()["duplicates"], 1)
        # A reading exactly at 3000 belongs to the second window and closes the first.
        edge = self.event(t=3000, rssi=-50)
        self.assertEqual(
            self.client.post(
                "/ml/readings", headers=self.headers, json=[edge]
            ).status_code,
            201,
        )
        rows = self.client.get("/ml/predictions?recordingID=unit-flow").json()
        self.assertEqual(len(rows), 1)
        self.assertEqual(
            rows[0]["features"],
            {
                "00000000": -70.0,
                "9F3C1A01": -74.0,
                "9F3C1A02": -105.0,
                "9F3C1A03": -105.0,
            },
        )
        self.assertIsNone(rows[0]["uncertainty_meters"])
        direct = self.client.post(
            "/ml/predict", headers=self.headers, json={"rows": [rows[0]["features"]]}
        ).json()["predictions"][0]
        self.assertEqual(rows[0]["x_m"], direct["x_m"])
        # Duplicate accepted even after closure; novel late data cannot rewrite a published bin.
        self.assertEqual(
            self.client.post(
                "/ml/readings", headers=self.headers, json=[events[0]]
            ).status_code,
            201,
        )
        self.assertEqual(
            self.client.post(
                "/ml/readings",
                headers=self.headers,
                json=[self.event(t=150, suffix="late")],
            ).status_code,
            409,
        )
        conflict = {**events[0], "rssi": -40}
        self.assertEqual(
            self.client.post(
                "/ml/readings", headers=self.headers, json=[conflict]
            ).status_code,
            409,
        )
        response = self.client.post(
            "/ml/process",
            headers=self.headers,
            json={"recordingID": "unit-flow", "through_t_ms": 6000},
        )
        self.assertEqual(response.status_code, 200, response.text)
        rows = self.client.get("/ml/predictions?recordingID=unit-flow").json()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["status"], "insufficient_beacons")
        self.assertIsNone(rows[0]["x_m"])
        self.assertEqual(
            self.client.post(
                "/ml/process",
                headers=self.headers,
                json={"recordingID": "unit-flow", "through_t_ms": 6000},
            ).json()["created"],
            0,
        )

    def test_batch_rolls_back_if_recording_metadata_conflicts(self):
        first = self.event(recording="atomic", t=100)
        bad = self.event(recording="atomic", beacon="9F3C1A01", t=200)
        bad["observerID"] = "OTHER"
        response = self.client.post(
            "/ml/readings", headers=self.headers, json=[first, bad]
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            self.client.get("/ml/metrics")
            .json()["events_by_recording"]
            .get("atomic", 0),
            0,
        )

    def test_concurrent_first_delivery_and_retries_are_idempotent(self):
        barrier = threading.Barrier(8)
        report = self.event(recording="concurrent")

        def send(_):
            barrier.wait(timeout=15)
            return self.client.post("/ml/readings", headers=self.headers, json=[report])

        with ThreadPoolExecutor(max_workers=8) as executor:
            responses = list(executor.map(send, range(8)))
        self.assertEqual([r.status_code for r in responses], [201] * 8)
        self.assertEqual(sum(r.json()["inserted"] for r in responses), 1)
        self.assertEqual(sum(r.json()["duplicates"] for r in responses), 7)

    def test_clock_bounds_and_utc_serialization(self):
        from ml_demo.config import MAX_DURATION_MS

        too_late = self.event(recording="max-bound", t=MAX_DURATION_MS)
        self.assertEqual(
            self.client.post(
                "/ml/readings", headers=self.headers, json=[too_late]
            ).status_code,
            422,
        )

    def test_utc_serialization(self):
        first = self.event(recording="utc-contract")
        first["seenAt"] = "2026-12-01T03:00:00.100+03:00"
        second = self.event(recording="utc-contract", beacon="9F3C1A01", t=200)
        self.client.post(
            "/ml/readings", headers=self.headers, json=[first, second]
        ).raise_for_status()
        self.client.post(
            "/ml/process",
            headers=self.headers,
            json={"recordingID": "utc-contract", "through_t_ms": 3000},
        ).raise_for_status()
        rows = self.client.get("/ml/predictions?recordingID=utc-contract").json()
        self.assertTrue(rows[0]["recordedAt"].endswith("+00:00"))


if __name__ == "__main__":
    unittest.main()
