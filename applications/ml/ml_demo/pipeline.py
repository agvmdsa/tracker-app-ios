"""One transaction per batch; event-time windows shared by API, MQTT and batch processing."""

import hashlib
import json
import statistics
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Literal

from ml_demo.config import FEATURES, MAX_DURATION_MS, MIN_BEACONS, MISSING, WINDOW_MS

from app.path_loss import distance_meters
from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator
from sqlalchemy import func, select

from ml_demo.storage import Event, Prediction, Recording, Sighting

EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
MAX_UTC_MS = (datetime.max.replace(tzinfo=timezone.utc) - EPOCH) // timedelta(
    milliseconds=1
)
MAX_BIGINT = 2**63 - 1


class Conflict(ValueError):
    pass


class Reading(BaseModel):
    model_config = ConfigDict(extra="forbid")
    eventID: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")
    recordingID: str = Field(
        min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$"
    )
    observerID: str = Field(min_length=1, max_length=64)
    anchorID: str
    rssi: StrictInt = Field(ge=-127, le=-1)
    t_ms: StrictInt = Field(ge=0, le=2**63 - 1)
    started_t_ms: StrictInt = Field(ge=0, le=2**63 - 1)
    startedTimestampMs: StrictInt = Field(ge=0, le=253402300799000)
    seenAt: datetime
    source: Literal["synthetic", "derived_fixture", "local_replay"]
    autoProcess: bool = True

    @model_validator(mode="after")
    def coherent(self):
        if self.anchorID not in FEATURES:
            raise ValueError(
                "Unknown beacon; identity must be an exact string from the contract"
            )
        delta = self.t_ms - self.started_t_ms
        if not 0 <= delta < MAX_DURATION_MS:
            raise ValueError("Event time is outside this laboratory recording")
        if self.seenAt.tzinfo is None or self.seenAt.utcoffset() is None:
            raise ValueError("seenAt must include its UTC offset")
        end_delta = (delta // WINDOW_MS + 1) * WINDOW_MS
        if (
            self.started_t_ms + end_delta > MAX_BIGINT
            or self.startedTimestampMs + end_delta > MAX_UTC_MS
        ):
            raise ValueError("Window end exceeds the supported recording clock")
        try:
            observed = self.seenAt.astimezone(timezone.utc)
        except (ValueError, OverflowError) as exc:
            raise ValueError("seenAt is outside the supported UTC range") from exc
        expected = EPOCH + timedelta(milliseconds=self.startedTimestampMs + delta)
        if abs(observed - expected) > timedelta(milliseconds=500):
            raise ValueError("Monotonic and wall clocks disagree by more than 500 ms")
        return self


def serialize_recordings(db, ids):
    if db.bind.dialect.name == "postgresql":
        for recording_id in sorted(set(ids)):
            key = int.from_bytes(
                hashlib.sha256(recording_id.encode()).digest()[:8], "big", signed=True
            )
            db.execute(select(func.pg_advisory_xact_lock(key)))
    elif db.bind.dialect.name == "sqlite":
        # Obtain the write lock before any optimistic event/recording SELECT.
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")


def process_recording(db, record, through, predictor):
    if hasattr(predictor, "for_recording"):
        # Roteador: gravações D2 (sala 10 x 5 m) usam o campeão D2; sem ele, a janela espera.
        predictor = predictor.for_recording(record.id)
        if predictor is None:
            return 0
    if through < record.closed_t:
        return 0
    if through > record.max_t + WINDOW_MS or through - record.start_t > MAX_DURATION_MS:
        raise Conflict("Watermark is too far beyond the observed recording")
    final_bin = (through - record.start_t) // WINDOW_MS
    closing_delta = final_bin * WINDOW_MS
    if (
        record.start_t + closing_delta > MAX_BIGINT
        or record.start_wall + closing_delta > MAX_UTC_MS
    ):
        raise Conflict("Watermark exceeds the supported recording clock")
    events = db.scalars(
        select(Event).where(
            Event.recording_id == record.id,
            Event.t_ms >= record.closed_t,
            Event.t_ms < record.start_t + final_bin * WINDOW_MS,
        )
    ).all()
    grouped = defaultdict(lambda: defaultdict(list))
    for event in events:
        grouped[(event.t_ms - record.start_t) // WINDOW_MS][event.beacon].append(
            event.rssi
        )
    count = 0
    first_bin = (record.closed_t - record.start_t) // WINDOW_MS
    for index in range(first_bin, final_bin):
        beacons = grouped.get(index)
        if not beacons:
            continue
        features = {
            b: float(statistics.median(beacons[b])) if b in beacons else float(MISSING)
            for b in FEATURES
        }
        enough = len(beacons) >= MIN_BEACONS
        prediction = (
            predictor.predict([features])[0] if enough else {"x_m": None, "y_m": None}
        )
        end = record.start_t + (index + 1) * WINDOW_MS
        db.add(
            Prediction(
                recording_id=record.id,
                window_index=index,
                end_t=end,
                recorded_at=EPOCH
                + timedelta(milliseconds=record.start_wall + end - record.start_t),
                features_json=json.dumps(features),
                n_beacons=len(beacons),
                samples=sum(len(v) for v in beacons.values()),
                status="predicted" if enough else "insufficient_beacons",
                x=prediction["x_m"],
                y=prediction["y_m"],
                model_id=predictor.model_id,
            )
        )
        count += 1
    record.closed_t = record.start_t + final_bin * WINDOW_MS
    return count


def ingest(db, reports, predictor):
    inserted, duplicates, created = 0, 0, 0
    touched = {}
    with db.begin():
        serialize_recordings(db, [r.recordingID for r in reports])
        for report in reports:
            canonical = json.dumps(
                report.model_dump(mode="json", exclude={"eventID"}), sort_keys=True
            )
            payload_sha = hashlib.sha256(canonical.encode()).hexdigest()
            existing = db.get(Event, report.eventID)
            if existing is not None:
                if existing.payload_sha != payload_sha:
                    raise Conflict("eventID was reused for a different payload")
                duplicates += 1
                continue
            rec = touched.get(report.recordingID)
            if rec is None:
                rec = db.scalar(
                    select(Recording)
                    .where(Recording.id == report.recordingID)
                    .with_for_update()
                )
            if rec is None:
                rec = Recording(
                    id=report.recordingID,
                    observer_id=report.observerID,
                    start_t=report.started_t_ms,
                    start_wall=report.startedTimestampMs,
                    max_t=report.started_t_ms,
                    closed_t=report.started_t_ms,
                    source=report.source,
                    auto_process=report.autoProcess,
                )
                db.add(rec)
                db.flush()
            if (
                rec.observer_id,
                rec.start_t,
                rec.start_wall,
                rec.source,
                rec.auto_process,
            ) != (
                report.observerID,
                report.started_t_ms,
                report.startedTimestampMs,
                report.source,
                report.autoProcess,
            ):
                raise Conflict("Recording metadata is immutable")
            if report.t_ms < rec.closed_t:
                raise Conflict("Late reading would rewrite an already closed window")
            sighting = Sighting(
                observer_id=report.observerID,
                anchor_id=report.anchorID,
                rssi=report.rssi,
                distance_meters=distance_meters(report.rssi),
                seen_at=report.seenAt.astimezone(timezone.utc),
                received_at=datetime.now(timezone.utc),
                sample_count=1,
                rssi_std_dev=None,
                device_model="laboratory:" + report.source,
            )
            db.add(sighting)
            db.flush()
            db.add(
                Event(
                    id=report.eventID,
                    payload_sha=payload_sha,
                    recording_id=rec.id,
                    beacon=report.anchorID,
                    rssi=report.rssi,
                    t_ms=report.t_ms,
                    sighting_id=sighting.id,
                )
            )
            db.flush()
            rec.max_t = max(rec.max_t, report.t_ms)
            touched[rec.id] = rec
            inserted += 1
        for rec in touched.values():
            if rec.auto_process:
                created += process_recording(db, rec, rec.max_t, predictor)
    return {"inserted": inserted, "duplicates": duplicates, "windows_created": created}


def process_pending(db, predictor, recording_id=None, through=None):
    created = 0
    with db.begin():
        if db.bind.dialect.name == "postgresql":
            ids = (
                [recording_id]
                if recording_id
                else list(db.scalars(select(Recording.id)).all())
            )
            serialize_recordings(db, ids)
        else:
            serialize_recordings(db, [])
            ids = (
                [recording_id]
                if recording_id
                else list(db.scalars(select(Recording.id)).all())
            )
        query = select(Recording).order_by(Recording.id).with_for_update()
        query = query.where(Recording.id.in_(ids))
        records = db.scalars(query).all()
        if recording_id and not records:
            raise Conflict("Unknown recording")
        for record in records:
            created += process_recording(
                db, record, record.max_t if through is None else through, predictor
            )
    return {"created": created, "recordings": len(records)}
