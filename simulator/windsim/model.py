"""Healthy turbine model (SPEC §7). Deterministic for a given seed and start time.

Wind = mean + diurnal cycle + park-wide Ornstein-Uhlenbeck process (temporal
correlation) + small per-turbine OU deviation (spatial correlation).
Power = reference curve + relative Gaussian noise. Storm hysteresis: above
cut-out the turbine stops (STOPPED, 0 kW) and restarts below SIM_RESTART_WIND_MS.

Fault scenarios (SPEC §7), demo assumptions:
- T2: yaw error from day 6, power x cos^3(yaw)
- T3: soiling, loss ramps linearly to the final loss over the ramp days, then constant
- T4: pitch offset from day 7, power x (1 - SIM_PITCH_LOSS_PCT_PER_DEG x offset)
  at all wind speeds (2.5 %/deg x 8 deg = 20 %)
- storm on day 5 (base wind forced to SIM_STORM_WIND_MS), gusts on all turbines

All parameters are demo assumptions, configured via SIM_* settings.
"""

import logging
import math
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from windsim.config import SimSettings
from windsim.seed import TurbineSpec

logger = logging.getLogger(__name__)


@dataclass
class _OrnsteinUhlenbeck:
    std: float
    decay: float  # exp(-dt / tau)
    value: float = 0.0

    def step(self, rng: random.Random) -> float:
        self.value = self.value * self.decay + math.sqrt(1 - self.decay**2) * self.std * rng.gauss()
        return self.value


@dataclass
class _TurbineState:
    spec: TurbineSpec
    deviation: _OrnsteinUhlenbeck
    stopped_for_storm: bool = False
    # Fault scenarios are tied to the seed position (T2-T4); API turbines stay healthy
    scenarios: bool = True


@dataclass
class ParkModel:
    settings: SimSettings
    turbines: list[TurbineSpec]
    rng: random.Random = field(init=False)
    _park: _OrnsteinUhlenbeck = field(init=False)
    _states: list[_TurbineState] = field(init=False)
    _gust_rng: random.Random = field(init=False)
    _extra_rng: random.Random = field(init=False)
    _direction: _OrnsteinUhlenbeck = field(init=False)
    _start: datetime | None = field(init=False, default=None)
    _gust_until: datetime | None = field(init=False, default=None)
    gust_starts: list[datetime] = field(init=False, default_factory=list)

    def __post_init__(self) -> None:
        s = self.settings
        self.rng = random.Random(s.sim_seed)
        # own stream: gusts never shift the healthy wind/power random sequence
        self._gust_rng = random.Random(s.sim_seed + 2)
        # own stream for the M10 quantities: wind, power and scenarios stay unchanged
        self._extra_rng = random.Random(s.sim_seed + 3)
        decay = math.exp(-s.sim_sample_interval_s / s.sim_wind_correlation_time_s)
        self._park = _OrnsteinUhlenbeck(std=s.sim_wind_std_ms, decay=decay)
        self._direction = _OrnsteinUhlenbeck(std=s.sim_wind_direction_std_deg, decay=decay)
        self._states = [
            _TurbineState(t, _OrnsteinUhlenbeck(std=s.sim_wind_turbine_std_ms, decay=decay))
            for t in self.turbines
        ]

    def add_turbine(self, spec: TurbineSpec) -> None:
        """Adopt a turbine at runtime (SPEC §7, M9): healthy, samples from the next step on."""
        if any(state.spec.id == spec.id for state in self._states):
            return
        s = self.settings
        decay = math.exp(-s.sim_sample_interval_s / s.sim_wind_correlation_time_s)
        deviation = _OrnsteinUhlenbeck(std=s.sim_wind_turbine_std_ms, decay=decay)
        self._states.append(_TurbineState(spec, deviation, scenarios=False))

    def begin(self, start: datetime) -> None:
        """Simulation start = beginning of day 1 of the scenario calendar (SPEC §7)."""
        self._start = start

    def _day_start(self, day: float) -> datetime:
        assert self._start is not None
        return self._start + timedelta(days=day - 1)

    def _diurnal(self, t: datetime) -> float:
        s = self.settings
        hour = t.hour + t.minute / 60 + t.second / 3600
        phase = 2 * math.pi * (hour - s.sim_wind_diurnal_peak_hour_utc) / 24
        return s.sim_wind_diurnal_amplitude_ms * math.cos(phase)

    def _in_storm(self, t: datetime) -> bool:
        s = self.settings
        begin = self._day_start(s.sim_storm_day) + timedelta(hours=s.sim_storm_start_hour)
        return begin <= t < begin + timedelta(hours=s.sim_storm_duration_h)

    def _gust_active(self, t: datetime) -> bool:
        """Short power drops on all turbines, sim_gusts_per_day on average."""
        s = self.settings
        if self._gust_until is not None and t < self._gust_until:
            return True
        chance = s.sim_gusts_per_day * s.sim_sample_interval_s / 86400
        if self._gust_rng.random() < chance:
            self._gust_until = t + timedelta(seconds=s.sim_gust_duration_s)
            self.gust_starts.append(t)
            logger.info(
                "gust at %s for %.0f s (-%.0f %%)",
                t.isoformat(),
                s.sim_gust_duration_s,
                s.sim_gust_drop_pct,
            )
            return True
        return False

    def step(self, t: datetime) -> list[dict[str, Any]]:
        """One sample per turbine for timestamp t (call with increasing t)."""
        if self._start is None:
            self._start = t
        s = self.settings
        base = s.sim_wind_mean_ms + self._diurnal(t) + self._park.step(self.rng)
        if self._in_storm(t):
            base = s.sim_storm_wind_ms
        gust = self._gust_active(t)
        direction = s.sim_wind_direction_mean_deg + self._direction.step(self._extra_rng)
        ambient = self._ambient(t)
        samples = []
        for i, state in enumerate(self._states):
            sample = self._sample(i, state, t, base, gust)
            sample.update(self._extras(state, sample, direction, ambient))
            samples.append(sample)
        return samples

    def _ambient(self, t: datetime) -> float:
        s = self.settings
        hour = t.hour + t.minute / 60 + t.second / 3600
        phase = 2 * math.pi * (hour - s.sim_ambient_temp_peak_hour_utc) / 24
        noise = s.sim_ambient_temp_noise_std_c * self._extra_rng.gauss()
        return s.sim_ambient_temp_mean_c + s.sim_ambient_temp_diurnal_c * math.cos(phase) + noise

    def _extras(
        self, state: _TurbineState, sample: dict[str, Any], direction: float, ambient: float
    ) -> dict[str, float]:
        """Wind direction, rotor speed, ambient temperature (SPEC §7, M10, demo model)."""
        s, spec, rng = self.settings, state.spec, self._extra_rng
        turbine_direction = direction + s.sim_wind_direction_turbine_std_deg * rng.gauss()
        wind = sample["wind_speed_ms"]
        if sample["status_flag"] == "STOPPED":
            rpm = 0.0
        else:
            if wind < spec.cut_in_speed_ms:  # idling below cut-in
                rpm = s.sim_rotor_min_rpm * wind / spec.cut_in_speed_ms
            else:
                rpm = s.sim_rotor_rated_rpm * wind / spec.curve.rated_wind_ms
                rpm = min(max(rpm, s.sim_rotor_min_rpm), s.sim_rotor_rated_rpm)
            rpm = max(0.0, rpm + s.sim_rotor_noise_std_rpm * rng.gauss())
        return {
            "wind_direction_deg": round(turbine_direction % 360, 1) % 360,
            "rotor_speed_rpm": round(rpm, 2),
            "ambient_temp_c": round(ambient, 2),
        }

    def _sample(
        self, index: int, state: _TurbineState, t: datetime, base_wind: float, gust: bool
    ) -> dict[str, Any]:
        s, spec, rng = self.settings, state.spec, self.rng
        wind = max(0.0, base_wind + state.deviation.step(rng))

        if wind > spec.cut_out_speed_ms:
            state.stopped_for_storm = True
        elif state.stopped_for_storm and wind < s.sim_restart_wind_ms:
            state.stopped_for_storm = False

        # Scenarios (SPEC §7): T2 = index 1 yaw, T3 = index 2 soiling, T4 = index 3 pitch
        if not state.scenarios:
            index = -1
        yaw = s.sim_yaw_noise_std_deg * rng.gauss()
        if index == 1 and t >= self._day_start(s.sim_t2_yaw_start_day):
            yaw += s.sim_t2_yaw_error_deg
        pitch_offset = 0.0
        if index == 3 and t >= self._day_start(s.sim_t4_pitch_start_day):
            pitch_offset = s.sim_t4_pitch_offset_deg
        soiling = 0.0
        if index == 2:
            elapsed = (t - self._day_start(1)) / timedelta(days=1)
            ramp = min(1.0, elapsed / s.sim_t3_soiling_ramp_days)
            soiling = s.sim_t3_soiling_final_loss_pct * ramp

        if state.stopped_for_storm:
            power, status = 0.0, "STOPPED"
        else:
            expected = spec.curve.power_at(wind) if wind >= spec.cut_in_speed_ms else 0.0
            factor = math.cos(math.radians(yaw)) ** 3  # cos^3 yaw loss
            factor *= 1 - soiling / 100
            factor *= max(0.0, 1 - s.sim_pitch_loss_pct_per_deg * pitch_offset / 100)
            if gust:
                factor *= 1 - s.sim_gust_drop_pct / 100
            noise = 1 + s.sim_power_noise_pct / 100 * rng.gauss()
            power = max(0.0, expected * factor * noise)
            status = "OPERATING"

        rated_wind = spec.curve.rated_wind_ms
        pitch = s.sim_pitch_noise_std_deg * rng.gauss() + pitch_offset
        if wind > rated_wind:
            pitch += s.sim_pitch_deg_per_ms_above_rated * (wind - rated_wind)
        load = power / spec.rated_power_kw
        temp = (
            s.sim_gen_temp_ambient_c
            + s.sim_gen_temp_load_rise_c * load
            + s.sim_gen_temp_noise_std_c * rng.gauss()
        )
        return {
            "turbine_id": str(spec.id),
            "timestamp": t.isoformat(),
            "wind_speed_ms": round(wind, 3),
            "active_power_kw": round(power, 2),
            "pitch_angle_deg": round(min(max(pitch, -5.0), 95.0), 2),
            "generator_temp_c": round(temp, 2),
            "yaw_error_deg": round(min(max(yaw, -180.0), 180.0), 2),
            "status_flag": status,
        }
