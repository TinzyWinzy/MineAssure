"""Verify migration 0018 -> 0019 preserves representative historical records."""

from __future__ import annotations

import os
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import sqlalchemy as sa
from alembic import command
from alembic.config import Config

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))

URL = os.environ["TEST_DATABASE_URL"]
if not URL.rsplit("/", 1)[-1].split("?")[0].endswith("_test"):
    raise RuntimeError("TEST_DATABASE_URL must name an isolated _test database")
os.environ["DATABASE_URL"] = URL

config = Config(str(ROOT / "apps" / "api" / "alembic.ini"))
config.set_main_option("script_location", str(ROOT / "apps" / "api" / "alembic"))


def insert_required(engine: sa.Engine, table: str, overrides: dict) -> dict:
    """Insert one row supplying only columns that are required without defaults."""
    insp = sa.inspect(engine)
    columns = {c["name"]: c for c in insp.get_columns(table)}
    values = {k: v for k, v in overrides.items() if k in columns}
    for name, col in columns.items():
        if name in values:
            continue
        if col["nullable"] or col.get("default") is not None or col.get("server_default") is not None:
            continue
        typ = str(col["type"]).lower()
        if "numeric" in typ or "decimal" in typ:
            values[name] = Decimal("1")
        elif "timestamp" in typ or "datetime" in typ:
            values[name] = datetime(2026, 9, 1, tzinfo=UTC)
        elif "boolean" in typ:
            values[name] = False
        elif "integer" in typ or "bigint" in typ:
            values[name] = 0
        else:
            values[name] = f"hist-{uuid4().hex[:8]}"
    with engine.begin() as conn:
        conn.execute(sa.text(f"INSERT INTO {table} ({', '.join(values)}) VALUES ({', '.join(':' + k for k in values)})"), values)
    return values


command.upgrade(config, "0018")
engine = sa.create_engine(URL)
prefix = uuid4().hex[:10]
org = f"hist-org-{prefix}"
site = f"hist-site-{prefix}"
user = f"hist-user-{prefix}"
contractor = f"hist-contractor-{prefix}"
contract = f"hist-contract-{prefix}"
cv = f"hist-cv-{prefix}"
invoice = f"hist-invoice-{prefix}"
line = f"hist-line-{prefix}"
work = f"hist-work-{prefix}"

insert_required(engine, "organisations", {"id": org, "name": "Historical migration tenant"})
insert_required(engine, "sites", {"id": site, "org_id": org, "name": "Historical site"})
insert_required(engine, "users", {"id": user, "email": f"{user}@demo.local", "hashed_password": "x"})
insert_required(engine, "contractors", {"id": contractor, "org_id": org, "name": "Historical supplier"})
insert_required(engine, "contracts", {"id": contract, "org_id": org, "site_id": site, "contractor_id": contractor, "title": "Historical contract"})
insert_required(engine, "contract_versions", {"id": cv, "org_id": org, "site_id": site, "contract_id": contract, "version_no": 1, "status": "approved", "effective_from": datetime(2026, 1, 1, tzinfo=UTC), "currency": "USD"})
insert_required(engine, "rate_lines", {"contract_version_id": cv, "work_code": "EQ-HIRE", "unit": "hour", "rate": Decimal("240.00")})
insert_required(engine, "invoices", {"id": invoice, "org_id": org, "site_id": site, "contractor_id": contractor, "contract_id": contract, "supplier_invoice_no": f"HIST-{prefix}", "currency": "USD", "created_by": user})
insert_required(engine, "invoice_lines", {"id": line, "invoice_id": invoice, "work_code": "EQ-HIRE", "work_reference": f"HIST-REF-{prefix}", "quantity": Decimal("160"), "unit": "hour", "unit_price": Decimal("240.00"), "service_date": datetime(2026, 9, 1, tzinfo=UTC)})
insert_required(engine, "work_records", {"id": work, "org_id": org, "site_id": site, "contractor_id": contractor, "contract_id": contract, "work_code": "EQ-HIRE", "work_reference": f"HIST-REF-{prefix}", "quantity": Decimal("145"), "unit": "hour", "service_date": datetime(2026, 9, 1, tzinfo=UTC), "status": "attested"})

command.upgrade(config, "head")
command.check(config)

with engine.connect() as conn:
    checks = {
        "organisations": conn.execute(sa.text("select count(*) from organisations where id=:v"), {"v": org}).scalar(),
        "contracts": conn.execute(sa.text("select count(*) from contracts where id=:v"), {"v": contract}).scalar(),
        "rate_lines": conn.execute(sa.text("select count(*) from rate_lines where contract_version_id=:v"), {"v": cv}).scalar(),
        "invoices": conn.execute(sa.text("select count(*) from invoices where id=:v"), {"v": invoice}).scalar(),
        "invoice_lines": conn.execute(sa.text("select count(*) from invoice_lines where id=:v"), {"v": line}).scalar(),
        "work_records": conn.execute(sa.text("select count(*) from work_records where id=:v"), {"v": work}).scalar(),
        "idempotency_records": conn.execute(sa.text("select count(*) from idempotency_records")).scalar(),
        "outbox_events": conn.execute(sa.text("select count(*) from outbox_events")).scalar(),
    }
print("MIGRATION_0019_PRESERVATION", checks)
assert all(checks[k] == 1 for k in ("organisations", "contracts", "rate_lines", "invoices", "invoice_lines", "work_records"))
