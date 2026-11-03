"""Healthy turbine model (SPEC §7). Deterministic for a given seed and start time.

Wind = mean + diurnal cycle + park-wide Ornstein-Uhlenbeck process (temporal
correlation) + small per-turbine OU deviation (spatial correlation).
Power = reference curve + relative Gaussian noise. Storm hysteresis: above
cut-out the turbine stops (STOPPED, 0 kW) and restarts below SIM_RESTART_WIND_MS.

All parameters are demo assumptions, configured via SIM_* settings.
"""

import math
import random
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from windsim.config import SimSettings
from windsim.seed import TurbineSpec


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


@dataclass
class ParkModel:
    settings: SimSettings
    turbines: list[TurbineSpec]
    rng: random.Random = field(init=False)
    _park: _OrnsteinUhlenbeck = field(init=False)
    _states: list[_TurbineState] = field(init=False)

    def __post_init__(self) -> None:
        s = self.settings
        self.rng = random.Random(s.sim_seed)
        decay = math.exp(-s.sim_sample_interval_s / s.sim_wind_correlation_time_s)
        self._park = _OrnsteinUhlenbeck(std=s.sim_wind_std_ms, decay=decay)
        self._states = [
            _TurbineState(t, _OrnsteinUhlenbeck(std=s.sim_wind_turbine_std_ms, decay=decay))
            for t in self.turbines
        ]

    def _diurnal(self, t: datetime) -> float:
        s = self.settings
        hour = t.hour + t.minute / 60 + t.second / 3600
        phase = 2 * math.pi * (hour - s.sim_wind_diurnal_peak_hour_utc) / 24
        return s.sim_wind_diurnal_amplitude_ms * math.cos(phase)

    def step(self, t: datetime) -> list[dict[str, Any]]:
        """One sample per turbine for timestamp t (call with increasing t)."""
        s = self.settings
        base = s.sim_wind_mean_ms + self._diurnal(t) + self._park.step(self.rng)
        return [self._sample(state, t, base) for state in self._states]

    def _sample(self, state: _TurbineState, t: datetime, base_wind: float) -> dict[str, Any]:
        s, spec, rng = self.settings, state.spec, self.rng
        wind = max(0.0, base_wind + state.deviation.step(rng))

        if wind > spec.cut_out_speed_ms:
            state.stopped_for_storm = True
        elif state.stopped_for_storm and wind < s.sim_restart_wind_ms:
            state.stopped_for_storm = False

        if state.stopped_for_storm:
            power, status = 0.0, "STOPPED"
        else:
            expected = spec.curve.power_at(wind) if wind >= spec.cut_in_speed_ms else 0.0
            power = max(0.0, expected * (1 + s.sim_power_noise_pct / 100 * rng.gauss()))
            status = "OPERATING"

        rated_wind = spec.curve.rated_wind_ms
        pitch = s.sim_pitch_noise_std_deg * rng.gauss()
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
            "yaw_error_deg": round(s.sim_yaw_noise_std_deg * rng.gauss(), 2),
            "status_flag": status,
        }
