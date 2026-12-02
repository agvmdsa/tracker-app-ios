"""Publish reproducible synthetic readings, or a clearly labelled derived-window fixture."""

import argparse
import json
import math
import os
import threading
from datetime import datetime, timedelta, timezone

import paho.mqtt.client as mqtt

from ml_demo.config import FEATURES, WINDOW_MS, local_host


def fixture(
    recording="mqtt-synthetic", auto_process=True, source="synthetic", medians=None
):
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    result = []
    for index in range(3):
        values = medians or [-70 - index, -74 + index, -78 - index, -82 + index]
        for beacon, value in zip(FEATURES, values):
            for offset, rssi in [
                (100, math.floor(value) - 2),
                (500, math.ceil(value) + 2),
            ]:
                t = index * WINDOW_MS + offset
                result.append(
                    {
                        "eventID": f"{recording}-{beacon}-{t}",
                        "recordingID": recording,
                        "observerID": "LAB-MQTT",
                        "anchorID": beacon,
                        "rssi": rssi,
                        "t_ms": t,
                        "started_t_ms": 0,
                        "startedTimestampMs": int(start.timestamp() * 1000),
                        "seenAt": (start + timedelta(milliseconds=t)).isoformat(),
                        "source": source,
                        "autoProcess": auto_process,
                    }
                )
    result.sort(key=lambda r: (r["t_ms"], r["anchorID"]))
    # A final timestamp advances the watermark and belongs to the next, unclosed bin.
    result.append(
        {
            **result[-1],
            "eventID": f"{recording}-watermark",
            "t_ms": 3 * WINDOW_MS,
            "seenAt": (start + timedelta(milliseconds=3 * WINDOW_MS)).isoformat(),
        }
    )
    return result


def publish(recording="mqtt-synthetic", auto_process=True, invalid=True):
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    connected = threading.Event()
    client.on_connect = lambda c, u, f, reason, p: (
        connected.set() if not reason.is_failure else None
    )
    client.connect(
        local_host(os.environ.get("BROKER_HOST", "127.0.0.1")),
        int(os.environ.get("BROKER_PORT", os.environ.get("MQTT_PORT", "21883"))),
        30,
    )
    client.loop_start()
    try:
        if not connected.wait(10):
            raise TimeoutError("Local broker connection timed out")
        events = fixture(recording, auto_process)
        payloads = [*events, events[0]]
        for report in payloads:
            info = client.publish(
                "tracker/LAB-MQTT/ml-readings", json.dumps(report), qos=1
            )
            info.wait_for_publish(10)
            if not info.is_published():
                raise TimeoutError("MQTT PUBACK timed out")
        if invalid:
            client.publish(
                "tracker/LAB-MQTT/ml-readings", '{"invalid":true}', qos=1
            ).wait_for_publish(10)
        return {
            "recordingID": recording,
            "valid_events": len(events),
            "duplicate_deliveries": 1,
            "invalid_messages": int(invalid),
            "source": "synthetic",
            "automatic_processing": auto_process,
        }
    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--recording", default="mqtt-synthetic")
    parser.add_argument("--batch", action="store_true")
    args = parser.parse_args()
    print(json.dumps(publish(args.recording, not args.batch)))
