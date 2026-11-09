"""Adopts turbines created via the backend API (SPEC §7, M9).

`TurbineCatalog` and `spec_from_api` are pure; `sync_turbines` does the HTTP calls
(stdlib urllib in a thread, no extra dependency) and feeds the model.
"""

import asyncio
import json
import logging
import urllib.request
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

from windsim.model import ParkModel
from windsim.seed import PowerCurve, TurbineSpec

logger = logging.getLogger(__name__)

# Seed turbines (db/seed/turbines.json and the T5+ copies) use this id pattern
SEED_ID_PREFIX = "00000000-0000-4000-8000-"


def is_seed_id(turbine_id: uuid.UUID) -> bool:
    return str(turbine_id).startswith(SEED_ID_PREFIX)


def spec_from_api(detail: dict[str, Any]) -> TurbineSpec:
    """`GET /api/v1/turbines/{id}` → simulator turbine."""
    curve = detail["power_curve"]
    return TurbineSpec(
        id=uuid.UUID(detail["id"]),
        name=detail["name"],
        cut_in_speed_ms=float(detail["cut_in_speed_ms"]),
        cut_out_speed_ms=float(detail["cut_out_speed_ms"]),
        rated_power_kw=float(detail["rated_power_kw"]),
        curve=PowerCurve(
            wind_speeds=tuple(float(p["wind_speed_ms"]) for p in curve),
            powers=tuple(float(p["power_kw"]) for p in curve),
        ),
    )


@dataclass
class TurbineCatalog:
    """Decides which listed turbines to adopt.

    First successful poll: every non-seed turbine at once (they existed before the
    simulator started, so the ingestion registry knows them). Later polls: a turbine is
    adopted on its second sighting, i.e. at least one poll interval after it appeared.
    Seed ids are never adopted from the API; SIM_TURBINE_COUNT keeps deciding about them.
    """

    known: set[uuid.UUID]
    _pending: set[uuid.UUID] = field(default_factory=set)
    _first: bool = True

    def poll(self, listed: Iterable[uuid.UUID]) -> list[uuid.UUID]:
        candidates = [i for i in listed if i not in self.known and not is_seed_id(i)]
        if self._first:
            adopt = candidates
            self._first = False
        else:
            adopt = [i for i in candidates if i in self._pending]
        self._pending = {i for i in candidates if i not in adopt}
        self.known.update(adopt)
        return adopt

    def forget(self, turbine_id: uuid.UUID) -> None:
        """Adoption failed (detail request): retry on the next poll."""
        self.known.discard(turbine_id)
        self._pending.add(turbine_id)


def _get_json(url: str, timeout_s: float) -> Any:
    with urllib.request.urlopen(url, timeout=timeout_s) as response:
        return json.load(response)


async def sync_turbines(
    model: ParkModel, catalog: TurbineCatalog, api_url: str, timeout_s: float
) -> None:
    """One poll: list turbines, load and add the ones the catalog adopts."""
    try:
        listing = await asyncio.to_thread(_get_json, f"{api_url}/turbines", timeout_s)
    except (OSError, ValueError) as exc:
        logger.warning("turbine list from %s not available (%s), retrying later", api_url, exc)
        return
    ids = [uuid.UUID(item["id"]) for item in listing["items"]]
    for turbine_id in catalog.poll(ids):
        try:
            detail = await asyncio.to_thread(
                _get_json, f"{api_url}/turbines/{turbine_id}", timeout_s
            )
            spec = spec_from_api(detail)
        except (OSError, ValueError, KeyError) as exc:
            logger.warning("turbine %s not loaded (%s), retrying later", turbine_id, exc)
            catalog.forget(turbine_id)
            continue
        model.add_turbine(spec)
        logger.info("adopted turbine %s (%s) from the API", spec.name, spec.id)


async def poll_turbines(
    model: ParkModel,
    catalog: TurbineCatalog,
    api_url: str,
    timeout_s: float,
    interval_s: float,
) -> None:
    """Background task for the whole simulator run."""
    while True:
        await asyncio.sleep(interval_s)
        await sync_turbines(model, catalog, api_url, timeout_s)
