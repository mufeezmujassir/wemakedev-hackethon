"""Run the synthetic seed with ``python -m app.seed``."""

import os
import sys


def main() -> int:
    password = os.environ.get("PROMISEGATE_SEED_PASSWORD")
    if not password:
        print("PROMISEGATE_SEED_PASSWORD must be set to seed demo users.", file=sys.stderr)
        return 2
    try:
        from app.seed.seed import seed_database

        seed_database(password)
    except Exception:  # noqa: BLE001 - CLI boundary must not expose DB diagnostics
        print("Synthetic seed failed; check database and migration configuration.", file=sys.stderr)
        return 1
    print("Synthetic seed completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
