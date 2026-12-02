"""Local HTTP calls shared by the two TrackerApp workflows; no DAG declarations."""

import json
import os
import urllib.request
from urllib.parse import urlparse


def call(path, payload=None, timeout=60):
    base = os.environ.get("DEMO_API_URL", "http://api:8000")
    if urlparse(base).hostname not in {"api", "127.0.0.1", "localhost"}:
        raise ValueError("Only this demo's local API is allowed")
    headers = {"Content-Type": "application/json", "X-API-Key": os.environ["API_KEY"]}
    request = urllib.request.Request(
        base + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers=headers,
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)
