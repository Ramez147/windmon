"""File heartbeat for Docker healthchecks of non-HTTP services.

The service touches the file regularly; `python -m app.core.heartbeat` exits 0
only if the file is fresh.
"""

import asyncio
import sys
import time
from pathlib import Path

from app.core.config import get_settings

INTERVAL_S = 5.0


async def heartbeat_loop(path: Path) -> None:
    while True:
        path.touch()
        await asyncio.sleep(INTERVAL_S)


def is_fresh(path: Path, max_age_s: float, now: float | None = None) -> bool:
    try:
        age = (time.time() if now is None else now) - path.stat().st_mtime
    except FileNotFoundError:
        return False
    return age <= max_age_s


def main() -> None:
    settings = get_settings()
    sys.exit(0 if is_fresh(settings.heartbeat_file, settings.heartbeat_max_age_s) else 1)


if __name__ == "__main__":
    main()
