from sqlalchemy import Column, Integer, String, JSON, DateTime, Float, Index, Boolean, UniqueConstraint
from datetime import datetime, timezone
from .database import Base


class User(Base):
    """User model with RBAC role support."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String, unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    display_name = Column(String, nullable=False, default="")
    role = Column(String, nullable=False, default="viewer")  # energy_manager, facility_operator, researcher, auditor
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    def __repr__(self) -> str:
        return f"<User id={self.id} username={self.username!r} role={self.role!r}>"


class AppConfig(Base):
    __tablename__ = "app_configs"
    key = Column(String, primary_key=True, index=True)
    value = Column(JSON)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class SimulationData(Base):
    __tablename__ = "simulation_data"
    id = Column(String, primary_key=True, index=True)
    data = Column(JSON)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class DailyMetrics(Base):
    __tablename__ = "daily_metrics"
    date = Column(String, primary_key=True, index=True) # YYYY-MM-DD
    metrics = Column(JSON)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class IndoorReading(Base):
    __tablename__ = "indoor_readings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    zone_id = Column(String, nullable=False)
    timestamp_utc = Column(DateTime, nullable=False)
    zone_temp_c = Column(Float, nullable=False)
    zone_rh_pct = Column(Float, nullable=False)
    co2_ppm = Column(Float)
    source = Column(String, nullable=False, default="unknown")
    ingest_key = Column(String)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_indoor_readings_timestamp_utc", "timestamp_utc"),
        Index("ix_indoor_readings_zone_id_timestamp_utc", "zone_id", "timestamp_utc"),
    )


class IndoorReadingRejected(Base):
    __tablename__ = "indoor_readings_rejected"

    id = Column(Integer, primary_key=True, autoincrement=True)
    zone_id = Column(String)
    timestamp_utc = Column(DateTime)
    raw_payload = Column(JSON)
    reason = Column(String, nullable=False)
    source = Column(String, nullable=False, default="unknown")
    ingest_key = Column(String)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_indoor_readings_rejected_timestamp_utc", "timestamp_utc"),
        Index("ix_indoor_readings_rejected_zone_id_timestamp_utc", "zone_id", "timestamp_utc"),
    )


class IndoorIngestIdempotency(Base):
    __tablename__ = "indoor_ingest_idempotency"

    ingest_key = Column(String, primary_key=True)
    source = Column(String, nullable=False, default="unknown")
    request_sha256 = Column(String, nullable=False)
    status = Column(String, nullable=False, default="ok")
    response_json = Column(JSON)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class AuditLog(Base):
    """
    Immutable audit trail entry (SEC-02 / AUTH-02).

    Each row records a user action (e.g. CSV_UPLOAD) with enough
    context to reconstruct what happened and by whom.
    """

    __tablename__ = "audit_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    user_id = Column(String, nullable=False, default="unknown")
    action = Column(String, nullable=False, index=True)
    details = Column(JSON, nullable=False, default=dict)

    def __repr__(self) -> str:
        return (
            f"<AuditLog id={self.id} action={self.action!r} "
            f"user_id={self.user_id!r} timestamp={self.timestamp}>"
        )


class WeatherObservation(Base):
    """
    Weather observation model for Automatic Weather System (AWS) data.

    Stores raw and quality-controlled weather observations from AWS stations.
    Each row is uniquely identified by the combination of (station_id, timestamp).
    """

    __tablename__ = "weather_observations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    station_id = Column(String, nullable=False, index=True)
    timestamp = Column(DateTime, nullable=False, index=True)
    source = Column(String, nullable=False, default="automatic_weather_system")
    temperature = Column(Float, nullable=True)
    humidity = Column(Float, nullable=True)
    pressure = Column(Float, nullable=True)
    ghi = Column(Float, nullable=True)
    wind_speed = Column(Float, nullable=True)
    wind_direction = Column(Float, nullable=True)
    rainfall = Column(Float, nullable=True)
    battery_voltage = Column(Float, nullable=True)
    quality_flag = Column(String, nullable=False, default="good")
    quality_messages = Column(JSON, nullable=True)
    raw_payload = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        UniqueConstraint("station_id", "timestamp", name="uq_weather_obs_station_ts"),
        Index("ix_weather_obs_station_id_timestamp", "station_id", "timestamp"),
    )

    def __repr__(self) -> str:
        return (
            f"<WeatherObservation id={self.id} station_id={self.station_id!r} "
            f"timestamp={self.timestamp} quality={self.quality_flag!r}>"
        )