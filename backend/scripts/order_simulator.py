"""Order-status lifecycle simulator driving PLACED -> ACCEPTED -> PREPARING -> OUT_FOR_DELIVERY -> DELIVERED.

Usage (from backend/ directory):
    python -m scripts.order_simulator --once
    python -m scripts.order_simulator --interval-seconds 15 --min-age-seconds 10
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import app.models  # noqa: F401, E402
from app.core.config import get_settings  # noqa: E402
from app.core.logging import configure_logging  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.order_service import advance_all_active_orders  # noqa: E402


def main() -> None:
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)

    parser = argparse.ArgumentParser(description="Advance active Twiggy Genie orders through lifecycle stages.")
    parser.add_argument("--once", action="store_true", help="Run a single simulation tick and exit.")
    parser.add_argument("--interval-seconds", type=int, default=15, help="Loop sleep interval in seconds.")
    parser.add_argument(
        "--min-age-seconds",
        type=int,
        default=0,
        help="Minimum seconds since last transition before advancing an order.",
    )
    args = parser.parse_args()

    while True:
        with SessionLocal() as db:
            transitions = advance_all_active_orders(db, min_step_age_seconds=args.min_age_seconds)
        print(json.dumps({"advanced_count": len(transitions), "transitions": transitions}))
        if args.once:
            break
        time.sleep(max(1, args.interval_seconds))


if __name__ == "__main__":
    main()
