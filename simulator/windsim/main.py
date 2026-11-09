import asyncio
import logging
import sys
import time

from windsim.catalog import TurbineCatalog, poll_turbines, sync_turbines
from windsim.clock import Simulation
from windsim.config import SimSettings
from windsim.malformed import MalformedInjector
from windsim.model import ParkModel
from windsim.publisher import AmqpPublisher
from windsim.seed import load_turbines

HEARTBEAT_INTERVAL_S = 5.0


async def run(settings: SimSettings) -> None:
    turbines = load_turbines(settings.seed_dir, settings.sim_turbine_count)
    publisher = AmqpPublisher(settings)
    await publisher.connect()

    last_beat = 0.0

    def heartbeat() -> None:
        nonlocal last_beat
        if time.monotonic() - last_beat >= HEARTBEAT_INTERVAL_S:
            settings.heartbeat_file.touch()
            last_beat = time.monotonic()

    model = ParkModel(settings, turbines)
    # Turbines created via the API (M9): existing ones join the backfill, later ones live
    catalog = TurbineCatalog(known={t.id for t in turbines})
    await sync_turbines(model, catalog, settings.sim_api_url, settings.sim_api_timeout_s)
    poller = asyncio.create_task(
        poll_turbines(
            model,
            catalog,
            settings.sim_api_url,
            settings.sim_api_timeout_s,
            settings.sim_turbine_refresh_s,
        )
    )

    simulation = Simulation(
        model=model,
        injector=MalformedInjector(settings.sim_malformed_rate, settings.sim_seed + 1),
        publish=publisher.publish,
        backfill_days=settings.sim_backfill_days,
        interval_s=settings.sim_sample_interval_s,
        time_factor=settings.sim_time_factor,
        batch_size=settings.sim_publish_batch,
        align_s=settings.sim_backfill_align_s,
        on_step=heartbeat,
    )
    try:
        await simulation.run()
    finally:
        poller.cancel()
        await publisher.close()


def healthcheck() -> None:
    """Exit 0 if the heartbeat file is fresh (Docker healthcheck)."""
    settings = SimSettings()
    try:
        age = time.time() - settings.heartbeat_file.stat().st_mtime
    except FileNotFoundError:
        sys.exit(1)
    sys.exit(0 if age <= 30 else 1)


def main() -> None:
    settings = SimSettings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)-7s [%(name)s] %(message)s",
    )
    asyncio.run(run(settings))


if __name__ == "__main__":
    if sys.argv[1:] == ["healthcheck"]:
        healthcheck()
    else:
        main()
