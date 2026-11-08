"""Application settings, loaded from environment variables / `.env`.

All thresholds and connection parameters live here; domain code receives them
as explicit arguments and never reads the environment itself.
"""

from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    log_level: str = "INFO"

    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str = "postgres"
    postgres_port: int = 5432

    db_connect_max_attempts: int = 10
    db_connect_initial_backoff_s: float = 1.0
    db_connect_max_backoff_s: float = 10.0

    seed_dir: Path = Path("/seed")

    rabbitmq_user: str
    rabbitmq_password: str
    rabbitmq_vhost: str = "/"
    rabbitmq_host: str = "rabbitmq"
    rabbitmq_port: int = 5672
    rabbitmq_management_port: int = 15672

    amqp_exchange: str = "telemetry"
    amqp_queue: str = "telemetry.raw"
    amqp_dlx: str = "telemetry.dlx"
    amqp_dlq: str = "telemetry.dlq"
    # Routing key from the telemetry exchange to the raw queue
    amqp_routing_key: str = "telemetry.raw"
    amqp_connect_max_attempts: int = 20
    amqp_connect_initial_backoff_s: float = 1.0
    amqp_connect_max_backoff_s: float = 10.0

    # Ingestion consumer: batch inserts, prefetch and retry on transient DB errors
    ingest_batch_size: int = 500
    ingest_batch_max_wait_s: float = 0.5
    ingest_prefetch: int = 1000
    ingest_retry_initial_backoff_s: float = 1.0
    ingest_retry_max_backoff_s: float = 15.0
    registry_refresh_s: float = 60.0
    heartbeat_file: Path = Path("/tmp/windmon-heartbeat")
    heartbeat_max_age_s: float = 30.0

    # Preprocessing (SPEC §5.1)
    bin_size_s: int = 600
    expected_sample_interval_s: float = 10.0
    min_samples_per_bin_pct: float = 70.0
    aggregation_grace_s: float = 30.0
    aggregation_interval_s: float = 10.0
    aggregation_max_bins_per_run: int = 500
    raw_retention_days: float = 14.0
    cleanup_hour_utc: int = 3

    # Power curve analysis and events (SPEC §5.2)
    min_expected_power_pct: float = 5.0
    analysis_window_bins: int = 2
    analysis_max_gap_bins: int = 3
    deviation_threshold_pct: float = 12.0
    close_threshold_pct: float = 10.0
    severity_medium_pct: float = 20.0
    severity_high_pct: float = 35.0
    event_stale_close_hours: float = 24.0
    event_merge_gap_hours: float = 24.0
    analysis_max_bins_per_run: int = 1000

    # Diagnostic engine (SPEC §5.3)
    diagnosis_min_bins: int = 3
    diag_yaw_median_deg: float = 8.0
    diag_yaw_max_std_deg: float = 3.0
    expected_pitch_below_rated_deg: float = 0.0
    diag_pitch_tolerance_deg: float = 5.0
    diag_gen_temp_max_c: float = 95.0
    diag_soiling_min_pct: float = 12.0
    diag_soiling_max_pct: float = 25.0
    diag_soiling_trend_pct_per_day: float = 0.5
    diag_soiling_history_days: float = 7.0
    diag_fallback_confidence: float = 0.2

    # Seed: turbines beyond turbines.json are generated as healthy copies of T1
    sim_turbine_count: int = 4

    # Read API (M7)
    api_max_limit: int = 5000
    status_stale_min: float = 30.0
    backfill_lag_s: float = 300.0
    backfill_recent_s: float = 120.0
    rabbitmq_management_timeout_s: float = 2.0
    # GET /park/daily (M10): default and maximum range in days
    park_daily_default_days: int = Field(default=8, ge=1)
    park_daily_max_days: int = Field(default=31, ge=1)
    # GET /turbines/{id}/insights (M11): default and maximum range in days
    insights_default_days: int = Field(default=8, ge=1)
    insights_max_days: int = Field(default=31, ge=1)
    # Component temperature warning limits for the cockpit (M11, demo assumptions);
    # the generator uses diag_gen_temp_max_c
    temp_warn_main_bearing_c: float = 60.0
    temp_warn_gearbox_oil_c: float = 70.0

    # Celery
    celery_worker_concurrency: int = 2

    # Plausibility bounds for incoming telemetry, inclusive (SPEC §4)
    validation_wind_speed_min_ms: float = 0.0
    validation_wind_speed_max_ms: float = 60.0
    validation_power_min_kw: float = -50.0
    validation_power_max_rated_factor: float = 1.2
    validation_pitch_min_deg: float = -5.0
    validation_pitch_max_deg: float = 95.0
    validation_generator_temp_min_c: float = -40.0
    validation_generator_temp_max_c: float = 200.0
    validation_yaw_error_min_deg: float = -180.0
    validation_yaw_error_max_deg: float = 180.0
    # Optional SCADA quantities (M10); wind direction is 0 <= x < 360 by definition
    validation_rotor_speed_max_rpm: float = 30.0
    validation_ambient_temp_min_c: float = -40.0
    validation_ambient_temp_max_c: float = 50.0
    validation_max_future_s: float = 300.0

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg://{quote(self.postgres_user, safe='')}:"
            f"{quote(self.postgres_password, safe='')}@"
            f"{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def amqp_url(self) -> str:
        return (
            f"amqp://{quote(self.rabbitmq_user, safe='')}:"
            f"{quote(self.rabbitmq_password, safe='')}@"
            f"{self.rabbitmq_host}:{self.rabbitmq_port}/{quote(self.rabbitmq_vhost, safe='')}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
