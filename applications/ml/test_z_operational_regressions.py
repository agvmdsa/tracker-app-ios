"""Regression checks for local consumers, training receipts and operational limits."""

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
import pandas as pd
from sqlalchemy.exc import OperationalError

import verify_training_dag as proof
from ml_demo import config, training_data
from ml_demo.producer import fixture


class OperationalTests(unittest.TestCase):
    def test_disconnect_clears_readiness_and_restarts_only_on_cleanup_failure(self):
        for fail_unlink in (False, True):
            with self.subTest(fail_unlink=fail_unlink):
                self.check_disconnect(fail_unlink)

    def check_disconnect(self, fail_unlink):
        from ml_demo import consumer

        with tempfile.TemporaryDirectory(dir=config.ROOT / ".local/runtime") as tmp:
            marker = Path(tmp) / "ready"
            client = Mock()
            stop, failed = consumer.threading.Event(), consumer.threading.Event()
            initial_clear = consumer.clear_ready
            fail_once = fail_unlink

            def clear(path):
                nonlocal fail_once
                if path.exists() and fail_once:
                    fail_once = False
                    raise OSError("injected disconnect unlink failure")
                initial_clear(path)

            def disconnect_during_session():
                client.on_subscribe(client, None, 1, [], None)
                self.assertTrue(marker.exists())
                client.on_disconnect(client, None, None, None, None)
                self.assertFalse(marker.exists())
                self.assertEqual(stop.is_set(), fail_unlink)
                self.assertEqual(failed.is_set(), fail_unlink)

            client.loop_start.side_effect = disconnect_during_session
            with (
                patch.dict(os.environ, CONSUMER_READY_FILE=str(marker)),
                patch.object(consumer, "clear_ready", side_effect=clear),
                patch.object(consumer, "create_tables"),
                patch.object(consumer, "Predictor"),
                patch.object(consumer.signal, "signal"),
                patch.object(consumer.mqtt, "Client", return_value=client),
                patch.object(consumer.threading, "Event", side_effect=[stop, failed]),
                patch.object(stop, "wait", return_value=True),
            ):
                if fail_unlink:
                    with self.assertRaisesRegex(RuntimeError, "restart"):
                        consumer.main()
                else:
                    consumer.main()
            client.loop_stop.assert_called_once()

    def check_subscription_failure(self, refused):
        from ml_demo import consumer

        client = Mock()
        reasons = [SimpleNamespace(is_failure=refused)]
        stop = consumer.threading.Event()
        failed = consumer.threading.Event()
        client.loop_start.side_effect = lambda: client.on_subscribe(
            client, None, 1, reasons, None
        )
        with (
            patch.object(consumer, "create_tables"),
            patch.object(consumer, "Predictor"),
            patch.object(consumer.signal, "signal"),
            patch.object(consumer.mqtt, "Client", return_value=client),
            patch.object(consumer.threading, "Event", side_effect=[stop, failed]),
            patch.object(
                stop, "wait", side_effect=lambda: self.assertTrue(stop.is_set())
            ),
            patch.object(
                Path, "write_text", side_effect=OSError("ready write failed")
            ) as write,
            patch.object(
                consumer,
                "clear_ready",
                side_effect=[None, OSError("unlink failed"), None],
            ) as clear,
            self.assertLogs(consumer.log, level="ERROR") as logged,
            self.assertRaisesRegex(RuntimeError, "restart"),
        ):
            consumer.main()
        self.assertTrue(failed.is_set())
        self.assertEqual(write.call_count, int(not refused))
        self.assertEqual(clear.call_count, 3)
        self.assertIn(
            "subscription refused" if refused else "readiness write",
            " ".join(logged.output).lower(),
        )
        client.disconnect.assert_called_once()
        client.loop_stop.assert_called_once()

    def test_refused_suback_requests_consumer_restart(self):
        self.check_subscription_failure(refused=True)

    def test_readiness_write_failure_requests_consumer_restart(self):
        self.check_subscription_failure(refused=False)

    def simulate_invalid_message(self, storage_failure=False):
        from ml_demo import consumer

        client = Mock()
        client.ack.return_value = consumer.mqtt.MQTT_ERR_SUCCESS
        marker = config.ROOT / ".local/runtime" / "test-consumer-failure-ready"
        self.addCleanup(marker.unlink, missing_ok=True)
        payload = b'{"private-raw-value":"private-raw-value"}'
        message = SimpleNamespace(
            topic="tracker/LAB/ml-readings", payload=payload, mid=3, qos=1
        )

        def deliver():
            client.on_subscribe(client, None, 1, [], None)
            client.on_message(client, None, message)
            if storage_failure:
                self.assertFalse(marker.exists())

        client.loop_start.side_effect = deliver
        with (
            patch.dict(os.environ, CONSUMER_READY_FILE=str(marker)),
            patch.object(consumer, "create_tables"),
            patch.object(consumer, "Predictor"),
            patch.object(consumer, "SessionLocal") as session,
            patch.object(consumer.signal, "signal"),
            patch.object(consumer.mqtt, "Client", return_value=client),
            patch.object(consumer.threading.Event, "wait", return_value=True),
        ):
            if storage_failure:
                session.begin.return_value.__exit__.side_effect = OperationalError(
                    "stmt", {}, RuntimeError()
                )
                client.disconnect.side_effect = OSError("disconnect also failed")
                with self.assertRaisesRegex(RuntimeError, "restart"):
                    consumer.main()
                client.ack.assert_not_called()
                client.loop_stop.assert_called_once()
            else:
                consumer.main()
                dead = session.begin.return_value.__enter__.return_value.add.call_args.args[
                    0
                ]
                self.assertNotIn("private-raw-value", dead.reason)
                self.assertEqual(dead.payload_sha, hashlib.sha256(payload).hexdigest())
                self.assertEqual(dead.topic, message.topic)
                client.ack.assert_called_once_with(3, 1)

    def test_dead_letter_failure_exits_without_ack_despite_cleanup_failure(self):
        self.simulate_invalid_message(storage_failure=True)

    def test_dead_letter_only_records_sanitized_reason(self):
        self.simulate_invalid_message()

    def test_reject_unrepresentable_window_end_before_ingestion(self):
        from ml_demo.pipeline import Reading

        row = fixture()[0]
        for changed in [
            {
                "startedTimestampMs": 253402300799000,
                "seenAt": "9999-12-31T23:59:59.100Z",
            },
            {"started_t_ms": 2**63 - 101, "t_ms": 2**63 - 1},
            {"seenAt": "9999-12-31T23:59:59-14:00"},
        ]:
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                Reading.model_validate({**row, **changed})

    def test_retry_receipt_is_validated_even_when_disk_matches_response(self):
        digest = hashlib.sha256(b"{}").hexdigest()
        identifier = "d1-" + hashlib.sha256(b"airflow-fixture").hexdigest()[:20]
        receipt = {
            "manifest_sha256": digest,
            "dataset_id": identifier,
            "status": "ready_for_training",
            "historical_features_exact_match": True,
            "training_consumption_check": {
                "fit_entrypoint": "ml_demo.d1_reader.fit",
                "train_rows": 872,
                "test_prediction_rows": 551,
                "maximum_coordinate_difference_m": 0.0,
                "holdout_used_for_selection": False,
                "model_saved": False,
            },
        }
        proof.validate_receipt(receipt, digest, receipt["dataset_id"])
        for update in [
            {"status": "prepared"},
            {"manifest_sha256": "stale"},
            {"historical_features_exact_match": False},
            {
                "training_consumption_check": {
                    **receipt["training_consumption_check"],
                    "maximum_coordinate_difference_m": 1.0,
                }
            },
        ]:
            with self.subTest(update=update), self.assertRaises(AssertionError):
                proof.validate_receipt(
                    {**receipt, **update}, digest, receipt["dataset_id"]
                )
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            dataset = root / ".local/training-data" / identifier
            dataset.mkdir(parents=True)
            (dataset / "manifest.json").write_bytes(b"{}")
            (dataset / "readiness.json").write_text(json.dumps(receipt))
            (root / "training-airflow-state.json").write_text(
                json.dumps(
                    {
                        "dag_run": {"state": "success", "run_id": "airflow-fixture"},
                        "tasks": [
                            {"task_id": task, "state": "success"}
                            for task in ("prepare_d1", "publish_training_readiness", "compare_models")
                        ],
                    }
                )
            )
            train = pd.DataFrame({"recording": [i % 41 for i in range(872)]})
            holdout = pd.DataFrame({"recording": [i % 26 for i in range(551)]})
            inventory = dict.fromkeys(
                ["recording", "csv_sha256", "metadata_sha256", "route_sha256"],
                "fixture",
            )

            source_root = root / ".local/bootstrap/acquisition"
            source_root.mkdir(parents=True)
            source_manifest = source_root / "manifest.json"
            source_manifest.write_text(json.dumps({"recordings": [inventory]}))

            def respond(request):
                if request.url.path.endswith("/verify"):
                    bad = {**receipt, "historical_features_exact_match": False}
                    (dataset / "readiness.json").write_text(json.dumps(bad))
                    return httpx.Response(200, json=bad)
                return httpx.Response(200, json={"manifest_sha256": digest})

            client = httpx.Client(
                base_url="http://localhost", transport=httpx.MockTransport(respond)
            )
            with (
                patch.object(proof, "ROOT", root),
                patch.object(
                    proof,
                    "load_prepared",
                    return_value=({"source_inventory": [inventory]}, train, holdout),
                ),
                patch.dict(proof.REFERENCE, selected_manifest_sha256=proof.sha(source_manifest)),
                patch.object(proof.httpx, "Client", return_value=client),
                self.assertRaisesRegex(AssertionError, "parity mismatch"),
            ):
                proof.verify(root)
            self.assertFalse((root / "training-verification.json").exists())

    def test_partition_hash_and_parser_share_bytes(self):
        content = b"date,recording,analysis_row,value\n20261125,a,1,5\n"
        entry = {
            "role": "train",
            "path": "x.csv",
            "rows": 1,
            "date": "20261125",
            "recording": "a",
            "sha256": hashlib.sha256(content).hexdigest(),
        }
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "x.csv"
            path.write_bytes(content)
            read_csv = pd.read_csv

            def replace_before_parse(source, **kwargs):
                path.write_bytes(content.replace(b",5\n", b",9\n"))
                return read_csv(source, **kwargs)

            with patch.object(pd, "read_csv", side_effect=replace_before_parse):
                frame = training_data.read_partitioned(
                    Path(temp), {"partitions": [entry]}, "train"
                )
            self.assertEqual(frame.value.iat[0], 5)

    def test_frozen_fold_reassignment_and_lost_fold_are_rejected(self):
        rows = [
            {
                "date": "20261125",
                "recording": str(i),
                "session": "D1-horario",
                "bin": 0,
                "analysis_row": i,
                "cv_fold": i,
                "x": 0,
                "y": 0,
                "n_beacons": 4,
                **dict.fromkeys(config.FEATURES, -70),
            }
            for i in range(5)
        ]
        train = pd.DataFrame(rows)
        holdout = pd.DataFrame(
            [
                {
                    **rows[0],
                    "recording": "h",
                    "date": "20261126",
                    "session": "D1-anti",
                    "analysis_row": 5,
                }
            ]
        ).drop(columns="cv_fold")
        reader = SimpleNamespace(
            folds=lambda frame: frame.recording.astype(int).to_numpy()
        )
        with patch.dict(
            training_data.REFERENCE,
            expected_train_windows=5,
            expected_train_recordings=5,
            expected_holdout_windows=1,
            expected_holdout_recordings=1,
        ):
            training_data.validate_split(train, holdout, reader)
            for bad in [(train.cv_fold + 1) % 5, train.cv_fold.replace(4, 3)]:
                with self.assertRaises(ValueError):
                    training_data.validate_split(
                        train.assign(cv_fold=bad), holdout, reader
                    )
