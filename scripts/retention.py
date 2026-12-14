"""Prune completed background jobs past their retention window.

Dry run by default. Audit events are never touched, see
docs/observability.md for why.

    apps/api/.venv/Scripts/python.exe scripts/retention.py --days 90 --apply
"""

import argparse
import json
import sys
from pathlib import Path

project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root / "apps" / "api"))

from app.db import SessionLocal  # noqa: E402
from app.services.retention import prune_jobs  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--days", type=int, default=90)
    parser.add_argument("--apply", action="store_true", help="delete, not just report")
    args = parser.parse_args()
    session = SessionLocal()
    try:
        report = prune_jobs(session, days=args.days, dry_run=not args.apply)
        print(json.dumps(report, indent=2, sort_keys=True))
    finally:
        session.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
