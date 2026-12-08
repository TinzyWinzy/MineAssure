"""Reset the synthetic demonstration database to its seeded state.

What it does
------------
1. Refuses to run when ENVIRONMENT is production.
2. Refuses to run when the connection is the restricted application role.
3. Refuses to run when any organisation other than the demo tenant exists, so a
   database that has ever held another tenant is never wiped.
4. Empties every public table except alembic_version, so migrations are never
   rewound, then reseeds the synthetic demo.

Why it exists
-------------
The demo fixture is stateful. Approving a line is immutable, exporting is final,
and a second visitor to a shared demonstration would meet a dead button. A
show floor needs a reset between visitors that takes seconds and cannot touch a
real tenant.

Usage
-----
    apps/api/.venv/Scripts/python.exe scripts/reset-demo.py --yes

The --yes flag is required because this deletes rows.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

API_ROOT = Path(__file__).resolve().parents[1] / "apps" / "api"
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

DEMO_ORG = "org-demo"
RESET_ENVIRONMENTS = ("development", "test")


def fail(message: str) -> None:
    print(f"refused: {message}", file=sys.stderr)
    raise SystemExit(1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--yes",
        action="store_true",
        help="confirm that synthetic demo rows may be deleted",
    )
    args = parser.parse_args()
    if not args.yes:
        fail("pass --yes to confirm deletion of synthetic demo rows")

    from sqlalchemy import text

    from app.config import settings
    from app.db import SessionLocal, engine

    if settings.environment not in RESET_ENVIRONMENTS:
        fail(
            f"ENVIRONMENT is {settings.environment!r}; reset is limited to "
            f"{', '.join(RESET_ENVIRONMENTS)}"
        )

    with engine.connect() as connection:
        current_user = connection.execute(text("SELECT current_user")).scalar_one()
        if current_user == "mineassure_app":
            fail(
                "connected as mineassure_app, which cannot truncate under its "
                "grants; use the owner connection for a schema reset"
            )

        tables = [
            row[0]
            for row in connection.execute(
                text(
                    "SELECT tablename FROM pg_tables "
                    "WHERE schemaname = 'public' AND tablename <> 'alembic_version'"
                )
            )
        ]
        if not tables:
            fail("no public tables found; run alembic upgrade head first")

        orgs = [
            row[0]
            for row in connection.execute(
                text("SELECT id FROM organisations ORDER BY id")
            )
        ]
        foreign = [org for org in orgs if org != DEMO_ORG]
        if foreign:
            fail(
                "database holds non-demo organisations and will not be wiped. "
                f"Found {', '.join(foreign)}"
            )

        quoted = ", ".join(f'"{name}"' for name in tables)
        connection.execute(text(f"TRUNCATE {quoted} CASCADE"))
        connection.commit()
        print(f"emptied {len(tables)} tables, alembic_version preserved")

    from seed import seed_demo

    db = SessionLocal()
    try:
        seed_demo(db)
        db.commit()
    finally:
        db.close()

    print(
        "demo reseeded. invoices ACME-2026-041, 042, 043 and the 145 hour "
        "attested work record are back in their opening state"
    )
    print(f"environment={settings.environment} database={engine.url.database}")


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUTF8", "1")
    main()
