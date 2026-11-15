#!/usr/bin/env python3
"""Check that .env.example and the code agree (standard library only).

- every variable in .env.example is used by a service (settings classes, compose, dashboard)
- every variable a service reads is documented in .env.example, with a comment
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIELD = re.compile(r"^    ([a-z][a-z0-9_]*): ", re.MULTILINE)
COMPOSE_VAR = re.compile(r"\$\{([A-Z][A-Z0-9_]*)")
DASHBOARD_VAR = re.compile(r'positive\("([A-Z][A-Z0-9_]*)"')


def settings_fields(path: Path) -> set[str]:
    return {name.upper() for name in FIELD.findall(path.read_text(encoding="utf-8"))}


def example_variables() -> tuple[set[str], set[str]]:
    variables, undocumented = set(), set()
    previous = ""
    for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        match = re.match(r"([A-Z][A-Z0-9_]*)=", line)
        if match:
            variables.add(match.group(1))
            if not previous.startswith("#") and not re.match(r"[A-Z][A-Z0-9_]*=", previous):
                undocumented.add(match.group(1))
        previous = line
    return variables, undocumented


def main() -> int:
    used = settings_fields(ROOT / "backend/app/core/config.py")
    used |= settings_fields(ROOT / "simulator/windsim/config.py")
    for compose in ("docker-compose.yml", "deploy/docker-compose.prod.yml"):
        used |= set(COMPOSE_VAR.findall((ROOT / compose).read_text(encoding="utf-8")))
    used |= set(DASHBOARD_VAR.findall((ROOT / "dashboard/src/app/layout.tsx").read_text(encoding="utf-8")))

    example, undocumented = example_variables()
    errors = [f"{name}: in .env.example, but not used by any service" for name in sorted(example - used)]
    errors += [f"{name}: used by a service, but missing in .env.example" for name in sorted(used - example)]
    errors += [f"{name}: in .env.example without a comment" for name in sorted(undocumented)]
    for error in errors:
        print(f"check_env: {error}")
    if not errors:
        print(f"check_env: OK ({len(example)} variables)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
