"""Simulator settings. All model parameters are demo assumptions (simulated data only)."""

from pathlib import Path
from urllib.parse import quote

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class SimSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    log_level: str = "INFO"
    seed_dir: Path = Path("/seed")
    heartbeat_file: Path = Path("/tmp/windmon-heartbeat")

    rabbitmq_user: str
    rabbitmq_password: str
    rabbitmq_vhost: str = "/"
    rabbitmq_host: str = "rabbitmq"
    rabbitmq_port: int = 5672
    amqp_exchange: str = "telemetry"
    amqp_queue: str = "telemetry.raw"
    amqp_dlx: str = "telemetry.dlx"
    amqp_dlq: str = "telemetry.dlq"
    amqp_routing_key: str = "telemetry.raw"
    amqp_connect_max_attempts: int = 20

    # Time model (SPEC §7)
    sim_seed: int = 42
    sim_turbine_count: int = Field(default=4, ge=1)
    sim_sample_interval_s: float = Field(default=10.0, gt=0)
    sim_backfill_days: float = Field(default=8.0, ge=0)
    # Backfill start is floored to this grid (s); 600 = the 10-minute bin grid
    sim_backfill_align_s: float = Field(default=600.0, gt=0)
    # Backfill speed limit in simulated seconds per real second; 0 = as fast as possible
    sim_time_factor: float = Field(default=0.0, ge=0)
    sim_publish_batch: int = Field(default=500, ge=1)
    sim_malformed_rate: float = Field(default=0.02, ge=0, le=1)

    # Turbines created via the API (SPEC §7, M9)
    sim_api_url: str = "http://backend:8000/api/v1"
    sim_api_timeout_s: float = Field(default=5.0, gt=0)
    # Should be >= REGISTRY_REFRESH_S so the ingestion knows a new turbine before its data
    sim_turbine_refresh_s: float = Field(default=60.0, gt=0)

    # Healthy turbine physics (demo assumptions)
    sim_restart_wind_ms: float = 20.0
    sim_wind_mean_ms: float = 8.0
    sim_wind_std_ms: float = 2.5
    sim_wind_correlation_time_s: float = Field(default=7200.0, gt=0)
    sim_wind_diurnal_amplitude_ms: float = 1.5
    sim_wind_diurnal_peak_hour_utc: float = 14.0
    sim_wind_turbine_std_ms: float = 0.5
    sim_power_noise_pct: float = 2.0
    sim_pitch_noise_std_deg: float = 0.3
    sim_pitch_deg_per_ms_above_rated: float = 2.0
    sim_yaw_noise_std_deg: float = 2.0
    sim_gen_temp_ambient_c: float = 35.0
    sim_gen_temp_load_rise_c: float = 30.0
    sim_gen_temp_noise_std_c: float = 1.0

    # Fault scenarios (SPEC §7); "day n" = n-th 24 h block from the backfill start
    sim_t2_yaw_error_deg: float = 20.0
    sim_t2_yaw_start_day: float = 6.0
    sim_t3_soiling_final_loss_pct: float = 15.0
    sim_t3_soiling_ramp_days: float = Field(default=8.0, gt=0)
    sim_t4_pitch_offset_deg: float = 8.0
    sim_t4_pitch_start_day: float = 7.0
    sim_pitch_loss_pct_per_deg: float = 2.5
    # Events
    sim_storm_day: float = 5.0
    sim_storm_start_hour: float = 12.0
    sim_storm_duration_h: float = 3.0
    sim_storm_wind_ms: float = 28.0
    sim_gusts_per_day: float = 4.0
    sim_gust_duration_s: float = 180.0
    # 15 %: the acceptance case "15 % for < 5 min" (SPEC §5.2); 30 % is the stress test
    sim_gust_drop_pct: float = 15.0

    # Additional SCADA quantities (SPEC §7, M10), own random stream sim_seed + 3
    sim_wind_direction_mean_deg: float = Field(default=240.0, ge=0, lt=360)
    sim_wind_direction_std_deg: float = Field(default=30.0, ge=0)
    sim_wind_direction_turbine_std_deg: float = Field(default=3.0, ge=0)
    sim_rotor_rated_rpm: float = Field(default=16.0, gt=0)
    sim_rotor_min_rpm: float = Field(default=6.0, ge=0)
    sim_rotor_noise_std_rpm: float = Field(default=0.2, ge=0)
    sim_ambient_temp_mean_c: float = 10.0
    sim_ambient_temp_diurnal_c: float = Field(default=4.0, ge=0)
    sim_ambient_temp_peak_hour_utc: float = Field(default=14.0, ge=0, lt=24)
    sim_ambient_temp_noise_std_c: float = Field(default=0.3, ge=0)

    # Operating events and component temperatures (SPEC §7, M11), streams sim_seed + 4 / + 5
    sim_maintenance_first_day: float = Field(default=2.0, ge=1)
    sim_maintenance_start_hour_utc: float = Field(default=8.0, ge=0, lt=24)
    sim_maintenance_duration_h: float = Field(default=4.0, ge=0)
    sim_faults_per_day: float = Field(default=0.3, ge=0)
    sim_fault_min_min: float = Field(default=30.0, gt=0)
    sim_fault_max_min: float = Field(default=120.0, gt=0)
    sim_bearing_temp_rise_c: float = 12.0
    sim_bearing_temp_load_rise_c: float = 18.0
    sim_gearbox_oil_temp_rise_c: float = 25.0
    sim_gearbox_oil_temp_load_rise_c: float = 25.0
    sim_component_temp_tau_min: float = Field(default=30.0, gt=0)
    sim_component_temp_noise_std_c: float = Field(default=0.3, ge=0)
    sim_t1_gearbox_oil_extra_c: float = Field(default=12.0, ge=0)
    sim_t1_gearbox_ramp_days: float = Field(default=8.0, gt=0)

    @property
    def amqp_url(self) -> str:
        return (
            f"amqp://{quote(self.rabbitmq_user, safe='')}:"
            f"{quote(self.rabbitmq_password, safe='')}@"
            f"{self.rabbitmq_host}:{self.rabbitmq_port}/{quote(self.rabbitmq_vhost, safe='')}"
        )
