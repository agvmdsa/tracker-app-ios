"""Read actual task states from this laboratory's Airflow metadata database."""

import argparse
import json
import os
from pathlib import Path

from sqlalchemy import create_engine, text


def capture(destination, dag_id="trackerapp_ml_batch"):
    engine = create_engine("postgresql+psycopg://lab:lab-only@127.0.0.1:" + os.environ.get("POSTGRES_PORT", "25432") + "/airflow")
    try:
        with engine.connect() as db:
            run = (
                db.execute(
                    text(
                        "SELECT id, dag_id, run_id, state FROM dag_run WHERE dag_id=:dag ORDER BY id DESC LIMIT 1"
                    ),
                    {"dag": dag_id},
                )
                .mappings()
                .one()
            )
            tasks = (
                db.execute(
                    text(
                        "SELECT task_id, state FROM task_instance WHERE dag_id=:dag AND run_id=:run ORDER BY task_id"
                    ),
                    {"dag": run["dag_id"], "run": run["run_id"]},
                )
                .mappings()
                .all()
            )
        result = {
            "dag_run": {k: v for k, v in run.items() if k != "id"},
            "tasks": [dict(row) for row in tasks],
        }
        destination.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result))
    finally:
        engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dag-id", default="trackerapp_ml_batch")
    args = parser.parse_args()
    capture(args.out, args.dag_id)
