"""MQTT 3.1.1 laboratory ingestion with application-level commit before QoS1 ACK."""

import hashlib
import json
import logging
import os
import signal
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import paho.mqtt.client as mqtt
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, OperationalError

from ml_demo import config
from ml_demo.lifecycle import clear_ready
from ml_demo.pipeline import Conflict, Reading, ingest
from ml_demo.predictor import Predictor
from ml_demo.storage import DeadLetter, SessionLocal, create_tables

log = logging.getLogger("ml_mqtt")


def main():
    logging.basicConfig(level=logging.INFO)
    ready = Path(
        os.environ.get(
            "CONSUMER_READY_FILE", str(config.ROOT / ".local/runtime/consumer-ready")
        )
    ).resolve()
    allowed = (config.ROOT / ".local/runtime").resolve()
    if not ready.is_relative_to(allowed) and not (
        os.environ.get("STACK_IN_DOCKER") == "1"
        and ready.is_relative_to(Path("/state"))
    ):
        raise ValueError("Readiness marker must belong to this demo")
    clear_ready(ready)
    create_tables()
    predictor = Predictor()
    host = config.local_host(os.environ.get("BROKER_HOST", "127.0.0.1"))
    port = int(os.environ.get("BROKER_PORT", os.environ.get("MQTT_PORT", "21883")))
    stop = threading.Event()
    failed = threading.Event()
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id="trackerapp-ml-demo-consumer",
        clean_session=False,
        manual_ack=True,
    )

    def on_connect(mqtt_client, userdata, flags, reason, properties):
        if not reason.is_failure:
            mqtt_client.subscribe("tracker/+/ml-readings", qos=1)

    def mark_failed(reason):
        log.error("%s; requesting restart", reason)
        failed.set()
        stop.set()
        try:
            clear_ready(ready)
        except OSError as exc:
            log.error("Could not remove readiness marker (%s)", type(exc).__name__)

    def on_subscribe(mqtt_client, userdata, mid, reasons, properties):
        if failed.is_set():
            return
        if any(reason.is_failure for reason in reasons):
            mark_failed("MQTT subscription refused")
            return
        try:
            ready.write_text("ready")
        except OSError as exc:
            mark_failed(f"Readiness write failed ({type(exc).__name__})")
            return
        log.info("subscribed to the local laboratory topic")

    def persist_message(message):
        try:
            report = Reading.model_validate(json.loads(message.payload))
            if message.topic != f"tracker/{report.observerID}/ml-readings":
                raise ValueError("Topic observer and payload observer differ")
            for attempt in range(3):
                try:
                    with SessionLocal() as db:
                        ingest(db, [report], predictor)
                    break
                except OperationalError:
                    if attempt == 2:
                        raise
                    time.sleep(0.25 * (attempt + 1))
        except (
            ValidationError,
            ValueError,
            Conflict,
            IntegrityError,
            json.JSONDecodeError,
        ) as exc:
            with SessionLocal.begin() as db:
                db.add(
                    DeadLetter(
                        topic=message.topic[:256],
                        payload_sha=hashlib.sha256(message.payload).hexdigest(),
                        reason=type(exc).__name__,
                        received_at=datetime.now(timezone.utc),
                    )
                )
            log.warning("invalid laboratory message recorded: %s", type(exc).__name__)

    def on_message(mqtt_client, userdata, message):
        if failed.is_set():
            return
        try:
            persist_message(message)
            if mqtt_client.ack(message.mid, message.qos) != mqtt.MQTT_ERR_SUCCESS:
                raise RuntimeError("MQTT acknowledgement failed")
        except Exception as exc:  # noqa: BLE001 -- exit the process on callback failure
            # Exceptions from a dead-letter INSERT/commit take the same restart path.
            mark_failed(f"Message handling failed ({type(exc).__name__})")

    client.on_connect, client.on_subscribe, client.on_message = (
        on_connect,
        on_subscribe,
        on_message,
    )

    def on_disconnect(*_):
        try:
            clear_ready(ready)
        except OSError as exc:
            mark_failed(f"Disconnect readiness cleanup failed ({type(exc).__name__})")

    client.on_disconnect = on_disconnect
    for name in ["SIGINT", "SIGTERM"]:
        signal.signal(getattr(signal, name), lambda *_: stop.set())
    client.connect(host, port, 30)
    client.loop_start()
    try:
        stop.wait()
    finally:
        cleanup_error = None
        for action in (lambda: clear_ready(ready), client.disconnect, client.loop_stop):
            try:
                action()
            except Exception as exc:  # noqa: BLE001 -- attempt every teardown operation
                log.error("Consumer cleanup failed (%s)", type(exc).__name__)
                cleanup_error = exc
        if cleanup_error is not None and not failed.is_set():
            raise RuntimeError("Consumer cleanup failed") from cleanup_error
    if failed.is_set():
        raise RuntimeError(
            "Consumer exits for bounded restart with its persistent MQTT session"
        )


if __name__ == "__main__":
    main()
