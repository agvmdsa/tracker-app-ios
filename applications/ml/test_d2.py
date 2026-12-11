"""Testes do preparo, das divisões e do roteamento D2 com uma sala sintética (sem os brutos)."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

from ml_demo import d2, d2_service

BEACONS_XY = {"00000000": (0.0, 5.0), "9F3C1A01": (0.0, 0.0), "9F3C1A02": (10.0, 5.0), "9F3C1A03": (10.0, 0.0)}


def synthetic_room(directory, seed=0, duplicate_label=True):
    """50 gravações de 60 s numa grade 10 x 5, RSSI por modelo log-distância + ruído."""
    rng = np.random.default_rng(seed)
    t0 = 1_000_000
    for i, (x, y) in enumerate((x, y) for y in range(5) for x in range(10)):
        start = t0 + i * 100_000
        point = "P38" if duplicate_label and i in (37, 38) else f"P{i + 1}"
        stem = f"20261209-{160000 + i:06d}_S7_{point}"
        rows = []
        for k, t in enumerate(range(start + 50, start + 60_000, 350)):
            beacon = d2.FEATURES[k % 4]
            bx, by = BEACONS_XY[beacon]
            d = max(0.5, np.hypot(bx - x, by - y))
            rssi = int(round(-68 - 20 * np.log10(d) + rng.normal(0, 3)))
            rows.append(
                {"t_ms": t, "timestamp_ms": 1796844434261 + t - start, "node": "ABCD", "model": "Pixel 6a",
                 "system_version": "16", "beacon": beacon, "rssi": rssi, "roll": 0, "pitch": 0, "yaw": 0,
                 "relative_altitude_m": 0, "pressure_kpa": 101, "motion_state": None, "motion_confidence": None,
                 "session": "S7", "point": point, "x": float(x), "y": float(y)}
            )
        rows.append({**rows[0]})  # uma duplicata exata
        rows.append({**rows[1], "t_ms": start + 61_000})  # fora do intervalo
        frame = pd.DataFrame(rows)
        frame["beacon"] = frame.beacon.astype(str)
        frame.to_csv(Path(directory) / f"{stem}.csv", index=False)
        meta = {
            "platform": "Android", "model": "Pixel 6a", "system_version": "16", "session": "S7", "point": point,
            "x": float(x), "y": float(y), "csv_file": f"{stem}.csv", "started_t_ms": start, "ended_t_ms": start + 60_000,
            "started_timestamp_ms": 1796844434261 + i * 100_000,
            "beacons": [{"id": b, "x": xy[0], "y": xy[1]} for b, xy in BEACONS_XY.items()],
            "positioning": {"center_rssi": -83.0, "reference_rssi": -68.05, "path_loss_exponent": 2.0},
        }
        (Path(directory) / f"{stem}.json").write_text(json.dumps(meta))


class D2PreparationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        synthetic_room(cls.tmp.name)
        cls.readings, cls.meta = d2.load(cls.tmp.name)
        cls.clean, cls.report = d2.clean(cls.readings, cls.meta)
        cls.frame = d2.windows(cls.clean, cls.meta)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_recording_identity_is_the_file_not_the_repeated_point_label(self):
        self.assertEqual(self.meta.recording.nunique(), 50)
        self.assertEqual((self.meta.point == "P38").sum(), 2)
        self.assertEqual(self.meta[["x", "y"]].drop_duplicates().shape[0], 50)

    def test_cleaning_removes_duplicates_and_out_of_interval_rows(self):
        self.assertEqual(self.report["exact_duplicates"], 50)
        self.assertEqual(self.report["outside_interval"], 50)
        self.assertNotIn("node", self.clean.columns)

    def test_windows_follow_the_serving_contract(self):
        self.assertEqual(list(self.frame.columns[2:6]), d2.FEATURES)
        self.assertTrue((self.frame.n_beacons >= d2.MIN_BEACONS).all())
        self.assertTrue(self.frame[d2.FEATURES].le(-1).all().all())
        self.assertEqual(self.frame.groupby("recording").window.max().max(), 19)

    def test_spatial_holdout_is_stratified_and_disjoint_from_cv(self):
        test_ids = d2.spatial_test_recordings(self.meta)
        self.assertEqual(len(test_ids), d2.SPATIAL_TEST_POINTS)
        blocks = self.meta.set_index("recording").loc[test_ids].x // 2
        self.assertEqual(blocks.value_counts().tolist(), [2] * 5)
        train, test = d2.split(self.frame, self.meta, "spatial")
        self.assertFalse(set(train.recording) & set(test.recording))
        for tr, va in d2.group_folds(train):
            self.assertFalse(set(train.recording.iloc[tr]) & set(train.recording.iloc[va]))

    def test_temporal_holdout_keeps_every_position_on_both_sides(self):
        train, test = d2.split(self.frame, self.meta, "temporal")
        self.assertEqual(set(train.recording), set(test.recording))
        self.assertTrue((test.window >= d2.TEMPORAL_TEST_FROM_WINDOW).all())

    def test_search_never_sees_the_holdout(self):
        train, test = d2.split(self.frame, self.meta, "spatial")
        best, table = d2.search("knn", train, d2.group_folds(train), n_jobs=1)
        moved = self.frame.copy()
        moved.loc[moved.recording.isin(test.recording), ["x", "y"]] = 0.0
        train2, _ = d2.split(moved, self.meta, "spatial")
        best2, _ = d2.search("knn", train2, d2.group_folds(train2), n_jobs=1)
        self.assertEqual(best["params"], best2["params"])
        self.assertEqual(len(table), len(d2.FAMILY["knn"].space["n_neighbors"]) * 2)

    def test_learned_models_beat_the_center_on_a_clean_room(self):
        train, test = d2.split(self.frame, self.meta, "spatial")
        center, _ = d2.evaluate(d2.make_estimator("center").fit(*d2.arrays(train)), test)
        forest, _ = d2.evaluate(d2.make_estimator("random_forest", {"n_estimators": 50}).fit(*d2.arrays(train)), test)
        self.assertLess(forest["mean_m"], center["mean_m"])

    def test_trilateration_recovers_a_noise_free_position(self):
        xy = np.array([BEACONS_XY[b] for b in d2.FEATURES])
        target = np.array([3.0, 2.0])
        rssi = -68 - 20 * np.log10(np.linalg.norm(xy - target, axis=1))
        estimate = d2.trilaterate(rssi[None, :], xy, -68.0, 2.0)[0]
        np.testing.assert_allclose(estimate, target, atol=1e-3)

    def test_kalman_is_causal_and_reduces_variance(self):
        values = np.r_[np.full(50, -80.0), np.full(50, -60.0)] + np.random.default_rng(1).normal(0, 4, 100)
        smooth = d2.kalman_1d(values)
        self.assertLess(np.std(np.diff(smooth)), np.std(np.diff(values)))
        np.testing.assert_allclose(d2.kalman_1d(values[:50]), smooth[:50])


class D2RoutingTests(unittest.TestCase):
    def test_router_keeps_d1_default_and_holds_d2_windows_until_deployed(self):
        default = mock.Mock(model_id="d1")
        router = d2_service.PredictorRouter(default)
        self.assertIs(router.for_recording("mqtt-synthetic"), default)
        self.assertIsNone(router.for_recording("d2-20261209-162714_S7_P1"))
        router.d2 = mock.Mock(model_id="d2-random_forest-v1")
        self.assertIs(router.for_recording("d2-x"), router.d2)
        self.assertEqual(router.model_id, "d1")

    def test_replay_events_satisfy_the_reading_contract_clock_check(self):
        with tempfile.TemporaryDirectory() as tmp:
            synthetic_room(tmp)
            with mock.patch.dict(os.environ, {"D2_INPUT_ROOT": tmp}):
                _, meta = d2.load(tmp)
                events = d2_service.replay_events(meta.recording.iloc[0])
        first = events[0]
        self.assertTrue(first["recordingID"].startswith(d2_service.REPLAY_PREFIX))
        self.assertFalse(first["autoProcess"])
        self.assertEqual(first["source"], "local_replay")
        wall = pd.Timestamp(first["seenAt"]).value // 1_000_000
        self.assertEqual(wall - first["startedTimestampMs"], first["t_ms"] - first["started_t_ms"])


if __name__ == "__main__":
    unittest.main()
