from datetime import datetime

from ml_demo import config  # Configure the repository API before importing app.

from app.database import Base, SessionLocal, engine
from app.models import Sighting
from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

__all__ = [
    "Base",
    "DeadLetter",
    "Event",
    "Prediction",
    "Recording",
    "SessionLocal",
    "Sighting",
    "create_tables",
    "engine",
]


class Recording(Base):
    __tablename__ = "ml_recordings"
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    observer_id: Mapped[str] = mapped_column(String(64))
    start_t: Mapped[int] = mapped_column(BigInteger)
    start_wall: Mapped[int] = mapped_column(BigInteger)
    max_t: Mapped[int] = mapped_column(BigInteger)
    closed_t: Mapped[int] = mapped_column(BigInteger)
    source: Mapped[str] = mapped_column(String(32))
    auto_process: Mapped[bool] = mapped_column(Boolean)


class Event(Base):
    __tablename__ = "ml_events"
    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    payload_sha: Mapped[str] = mapped_column(String(64))
    recording_id: Mapped[str] = mapped_column(
        ForeignKey("ml_recordings.id"), index=True
    )
    beacon: Mapped[str] = mapped_column(String(8))
    rssi: Mapped[int] = mapped_column(Integer)
    t_ms: Mapped[int] = mapped_column(BigInteger, index=True)
    sighting_id: Mapped[int] = mapped_column(ForeignKey("sightings.id"))


class Prediction(Base):
    __tablename__ = "ml_predictions"
    __table_args__ = (UniqueConstraint("recording_id", "window_index"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    recording_id: Mapped[str] = mapped_column(
        ForeignKey("ml_recordings.id"), index=True
    )
    window_index: Mapped[int] = mapped_column(Integer)
    end_t: Mapped[int] = mapped_column(BigInteger)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    features_json: Mapped[str] = mapped_column(Text)
    n_beacons: Mapped[int] = mapped_column(Integer)
    samples: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(32))
    x: Mapped[float | None] = mapped_column(Float, nullable=True)
    y: Mapped[float | None] = mapped_column(Float, nullable=True)
    model_id: Mapped[str] = mapped_column(String(128))


class DeadLetter(Base):
    __tablename__ = "ml_dead_letters"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    topic: Mapped[str] = mapped_column(String(256))
    payload_sha: Mapped[str] = mapped_column(String(64))
    reason: Mapped[str] = mapped_column(String(500))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


def create_tables():
    Base.metadata.create_all(engine)
