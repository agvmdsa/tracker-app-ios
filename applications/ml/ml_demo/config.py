"""Configuration derived from the frozen protocol and local model contract."""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = Path(os.environ.get("ML_ASSETS_DIR", ROOT / ".local/bootstrap/serving")).resolve()
if not all((ASSETS / name).is_file() for name in ("protocol.json", "input_contract.json", "provenance.json")):
    raise RuntimeError(
        "Local serving bootstrap missing. Run python tools/bootstrap_serving.py --source-assets <verified-assets-directory> "
        "from applications/ml; the model and derived fixtures stay in .local and are not committed."
    )
PROTOCOL = json.loads((ASSETS / "protocol.json").read_text())
CONTRACT = json.loads((ASSETS / "input_contract.json").read_text())
PROVENANCE = json.loads((ASSETS / "provenance.json").read_text())
FEATURES = CONTRACT["feature_order"]
WINDOW_MS = PROTOCOL["window_ms"]
MIN_BEACONS = PROTOCOL["min_beacons"]
MISSING = PROTOCOL["missing_rssi"]
MAX_DURATION_MS = 3_600_000  # Bound one laboratory recording to one hour.
assert FEATURES == PROTOCOL["features"]

for key, value in {
    "MLFLOW_DISABLE_TELEMETRY": "true",
    "DO_NOT_TRACK": "1",
    "MLFLOW_DISABLE_AGENT_HINT": "1",
    "MLFLOW_ENABLE_ARTIFACTS_PROGRESS_BAR": "false",
}.items():
    os.environ[key] = value
API_ROOT = ROOT.parent / "api"
if not (API_ROOT / "app/main.py").is_file():
    raise RuntimeError("Repository API missing: expected applications/api/app/main.py next to applications/ml")
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))
RUNTIME = ROOT / ".local/runtime"
RUNTIME.mkdir(parents=True, exist_ok=True)
os.environ.setdefault(
    "DATABASE_URL", "sqlite:///" + (RUNTIME / "native.sqlite").as_posix()
)
os.environ.setdefault("API_KEY", "local-lab-key")
os.environ.setdefault("MQTT_HOST", "")


def local_host(host):
    allowed = {"127.0.0.1", "localhost", "::1"}
    if os.environ.get("STACK_IN_DOCKER") == "1":
        allowed.update({"postgres", "mosquitto", "api", "mlflow"})
    if host not in allowed:
        raise ValueError(
            "This demo only connects to loopback or its own Compose services"
        )
    return host


from sqlalchemy.engine import make_url

db_url = make_url(os.environ["DATABASE_URL"])
if db_url.get_backend_name() == "postgresql":
    local_host(db_url.host)
elif db_url.get_backend_name() != "sqlite" or str(db_url.database).startswith(
    ("\\\\", "//")
):
    raise ValueError("Only local Postgres/SQLite is supported")
