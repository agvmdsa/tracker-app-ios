"""Add /ml routes to the unchanged public API; keep all existing contracts."""

import json
from datetime import timezone
from typing import Annotated, Any

from ml_demo.config import CONTRACT, PROVENANCE, ROOT

# isort: split
from app.database import engine, get_db
from app.main import app, require_api_key
from fastapi import Depends, HTTPException, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field, StrictInt
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ml_demo.pipeline import Conflict, Reading, ingest, process_pending
from ml_demo.predictor import Predictor
from ml_demo.storage import DeadLetter, Event, Prediction, Recording, create_tables

Db = Annotated[Session, Depends(get_db)]


@app.on_event("startup")
def load_static_model():
    from ml_demo import d2_service

    create_tables()
    d2_predictor = None
    try:
        d2_predictor = d2_service.load_active()
    except Exception as exc:  # O D1 continua servindo mesmo sem o campeão D2.
        app.state.d2_error = str(exc)[:300]
    app.state.predictor = d2_service.PredictorRouter(Predictor(), d2_predictor)


class FeatureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rows: list[dict[str, Any]] = Field(min_length=1, max_length=1000)


class ProcessRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recordingID: str | None = None
    through_t_ms: StrictInt | None = Field(default=None, ge=0)


@app.post("/ml/predict", dependencies=[Depends(require_api_key)])
def predict(request: FeatureRequest):
    try:
        predictions = app.state.predictor.predict(request.rows)
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from exc
    return {
        "predictions": predictions,
        "model_id": app.state.predictor.model_id,
        "model_source_uri": app.state.predictor.source_uri,
        "scope": PROVENANCE["scope"],
        "units": "metres",
    }


@app.post("/ml/readings", status_code=201, dependencies=[Depends(require_api_key)])
def readings(reports: list[Reading], db: Db):
    if not 1 <= len(reports) <= 1000:
        raise HTTPException(422, "Batch must contain 1..1000 readings")
    try:
        return ingest(db, reports, app.state.predictor)
    except (Conflict, IntegrityError) as exc:
        db.rollback()
        raise HTTPException(
            409, "Conflicting or late event: " + str(exc)[:200]
        ) from exc


@app.post("/ml/process", dependencies=[Depends(require_api_key)])
def process(request: ProcessRequest, db: Db):
    try:
        return process_pending(
            db, app.state.predictor, request.recordingID, request.through_t_ms
        )
    except (Conflict, IntegrityError) as exc:
        db.rollback()
        raise HTTPException(409, str(exc)[:200]) from exc


@app.get("/ml/health")
def ml_health(db: Db):
    db.execute(select(1)).scalar_one()
    return {
        "status": "ready",
        "model_id": app.state.predictor.model_id,
        "model_source_uri": app.state.predictor.source_uri,
        "scope": PROVENANCE["scope"],
        "database": engine.dialect.name,
        "contract": CONTRACT,
    }


@app.get("/ml/metrics")
def metrics(db: Db):
    return {
        "events": db.scalar(select(func.count()).select_from(Event)),
        "windows": db.scalar(select(func.count()).select_from(Prediction)),
        "predicted": db.scalar(
            select(func.count())
            .select_from(Prediction)
            .where(Prediction.status == "predicted")
        ),
        "dead_letters": db.scalar(select(func.count()).select_from(DeadLetter)),
        "events_by_recording": dict(
            db.execute(
                select(Event.recording_id, func.count()).group_by(Event.recording_id)
            ).all()
        ),
        "sources": dict(
            db.execute(
                select(Recording.source, func.count()).group_by(Recording.source)
            ).all()
        ),
        "static_evaluation_reference": PROVENANCE["evaluation_reference"],
        "scope": PROVENANCE["scope"],
    }


@app.get("/ml/predictions")
def predictions(
    db: Db,
    recordingID: str | None = None,
    limit: int = Query(100, ge=1, le=1000),
):
    query = select(Prediction, Recording).join(
        Recording, Prediction.recording_id == Recording.id
    )
    if recordingID:
        query = query.where(Recording.id == recordingID)
    rows = db.execute(query.order_by(Prediction.id.desc()).limit(limit)).all()
    return [
        {
            "id": p.id,
            "recordingID": r.id,
            "observerID": r.observer_id,
            "window_index": p.window_index,
            "end_t_ms": p.end_t,
            "recordedAt": (
                p.recorded_at.replace(tzinfo=timezone.utc)
                if p.recorded_at.tzinfo is None
                else p.recorded_at.astimezone(timezone.utc)
            ).isoformat(),
            "features": json.loads(p.features_json),
            "n_beacons": p.n_beacons,
            "samples": p.samples,
            "status": p.status,
            "x_m": p.x,
            "y_m": p.y,
            "uncertainty_meters": None,
            "source": r.source,
            "model_id": p.model_id,
        }
        for p, r in rows
    ]


@app.get("/ml/dashboard", response_class=HTMLResponse)
def dashboard():
    return (ROOT / "dashboard.html").read_text(encoding="utf-8")


class TrainingDatasetRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")


def training_call(function, *args):
    try:
        return function(*args)
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(404, "Local training input/artifact unavailable") from exc
    except (ValueError, AssertionError) as exc:
        raise HTTPException(
            409, "Training dataset validation failed: " + str(exc)[:300]
        ) from exc


@app.post("/ml/training-datasets", dependencies=[Depends(require_api_key)])
def prepare_training_dataset(request: TrainingDatasetRequest):
    from ml_demo.training_data import prepare

    return training_call(prepare, request.dataset_id)


@app.get("/ml/training-datasets/{dataset_id}", dependencies=[Depends(require_api_key)])
def describe_training_dataset(dataset_id: str):
    from ml_demo.training_data import describe

    return training_call(describe, dataset_id)


@app.post(
    "/ml/training-datasets/{dataset_id}/verify", dependencies=[Depends(require_api_key)]
)
def verify_training_dataset(dataset_id: str):
    from ml_demo.training_data import prove_consumable

    return training_call(prove_consumable, dataset_id)


@app.post("/ml/training-datasets/{dataset_id}/experiments", dependencies=[Depends(require_api_key)])
def run_training_experiments(dataset_id: str):
    from ml_demo.experiments import record_experiments

    return training_call(record_experiments, dataset_id)


# --------------------------------------------------------------------------- D2


class D2ActivateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")


class D2ReplayRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    recordings: list[str] | None = Field(default=None, max_length=50)


@app.post("/ml/d2/datasets", dependencies=[Depends(require_api_key)])
def prepare_d2_dataset(request: TrainingDatasetRequest):
    from ml_demo import d2_service

    return training_call(d2_service.prepare, request.dataset_id)


@app.post("/ml/d2/datasets/{dataset_id}/experiments", dependencies=[Depends(require_api_key)])
def run_d2_experiments(dataset_id: str):
    from ml_demo import d2_service

    return training_call(d2_service.record_experiments, dataset_id)


@app.post("/ml/d2/activate", dependencies=[Depends(require_api_key)])
def activate_d2(request: D2ActivateRequest):
    from ml_demo import d2_service

    reference = training_call(d2_service.activate, request.dataset_id)
    app.state.predictor.d2 = training_call(d2_service.load_active)
    return {**reference, "model_id": app.state.predictor.d2.model_id}


@app.post("/ml/d2/replay", dependencies=[Depends(require_api_key)])
def replay_d2(request: D2ReplayRequest):
    from ml_demo import d2_service

    return training_call(d2_service.publish_replay, request.recordings)


@app.post("/ml/d2/predict", dependencies=[Depends(require_api_key)])
def predict_d2(request: FeatureRequest):
    predictor = app.state.predictor.d2
    if predictor is None:
        raise HTTPException(503, "Nenhum campeão D2 implantado; execute a DAG trackerapp_d2_pipeline")
    try:
        predictions = predictor.predict(request.rows)
    except (ValueError, TypeError) as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"predictions": predictions, "model_id": predictor.model_id, "model_source_uri": predictor.source_uri, "units": "metres (sala D2, origem no beacon Amarelo)"}


@app.get("/ml/d2/summary")
def d2_summary():
    from ml_demo import d2_service

    try:
        experiments = d2_service.latest_experiments()
    except FileNotFoundError:
        experiments = None
    predictor = app.state.predictor.d2
    return {
        "active_model_id": predictor.model_id if predictor else None,
        "active_model_uri": predictor.source_uri if predictor else None,
        "load_error": getattr(app.state, "d2_error", None),
        "experiments": experiments,
    }


@app.get("/ml/d2/live")
def d2_live(db: Db):
    from ml_demo import d2_service

    return training_call(d2_service.live_evaluation, db)


@app.get("/ml/d2/dashboard", response_class=HTMLResponse)
def d2_dashboard():
    return (ROOT / "dashboard_d2.html").read_text(encoding="utf-8")
