"""The same persisted-window processing used by the Airflow task, without Airflow."""

import json
import os
import urllib.request
from urllib.parse import urlparse

from ml_demo.config import local_host


def run():
    base = os.environ.get("DEMO_API_URL", "http://127.0.0.1:" + os.environ.get("API_PORT", "28000"))
    local_host(urlparse(base).hostname)
    request = urllib.request.Request(
        base + "/ml/process",
        data=b"{}",
        headers={
            "Content-Type": "application/json",
            "X-API-Key": os.environ.get("API_KEY", "local-lab-key"),
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


if __name__ == "__main__":
    print(json.dumps(run()))
