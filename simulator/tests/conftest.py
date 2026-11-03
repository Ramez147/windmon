import os
from pathlib import Path

import pytest

from windsim.config import SimSettings
from windsim.seed import TurbineSpec, load_turbines

SEED_DIR = Path(os.environ.get("SEED_DIR", Path(__file__).resolve().parents[2] / "db" / "seed"))


@pytest.fixture
def settings() -> SimSettings:
    return SimSettings(
        _env_file=None,
        rabbitmq_user="x",
        rabbitmq_password="x",
        seed_dir=SEED_DIR,
    )


@pytest.fixture
def turbines(settings: SimSettings) -> list[TurbineSpec]:
    return load_turbines(SEED_DIR, 4)
