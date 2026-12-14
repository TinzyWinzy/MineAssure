"""Composite keys stop cross-tenant links in the database, not in code.

Application checks are tested elsewhere. These tests bypass them on
purpose by writing rows straight through the session, and the database
must still refuse the link.
"""

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Contract, Contractor, Invoice, ReconciliationRun, Site

BASE_DATE = "2026-10-10"


def foreign_contract(db, pilot):
    site = Site(
        id=pilot["id"]("foreign-site"),
        org_id=pilot["foreign_org"],
        name="Foreign site",
    )
    contractor = Contractor(
        id=pilot["id"]("foreign-supplier"),
        org_id=pilot["foreign_org"],
        name="Foreign supplier",
    )
    db.add_all([site, contractor])
    db.flush()
    contract = Contract(
        id=pilot["id"]("foreign-contract"),
        org_id=pilot["foreign_org"],
        site_id=site.id,
        contractor_id=contractor.id,
        title="Foreign contract",
    )
    db.add(contract)
    db.flush()
    return contract


def test_invoice_cannot_link_a_contract_from_another_org(db, pilot):
    contract = foreign_contract(db, pilot)
    db.add(
        Invoice(
            id=pilot["id"]("cross-invoice"),
            org_id=pilot["org"],
            site_id=pilot["site"],
            contract_id=contract.id,
            contractor_id=pilot["contract"].contractor_id,
            supplier_invoice_no="CROSS-1",
            currency="USD",
        )
    )
    with pytest.raises(IntegrityError) as caught:
        db.flush()
    assert "fk_invoices_contract_org" in str(caught.value)


def test_invoice_cannot_link_a_site_from_another_org(db, pilot):
    foreign_site = Site(
        id=pilot["id"]("foreign-site-2"),
        org_id=pilot["foreign_org"],
        name="Foreign site 2",
    )
    db.add(foreign_site)
    db.flush()
    db.add(
        Invoice(
            id=pilot["id"]("cross-site-invoice"),
            org_id=pilot["org"],
            site_id=foreign_site.id,
            supplier_invoice_no="CROSS-2",
            currency="USD",
        )
    )
    with pytest.raises(IntegrityError) as caught:
        db.flush()
    assert "fk_invoices_site_org" in str(caught.value)


def test_run_cannot_link_an_invoice_from_another_org(db, pilot):
    contract = foreign_contract(db, pilot)
    foreign_invoice = Invoice(
        id=pilot["id"]("foreign-invoice"),
        org_id=pilot["foreign_org"],
        site_id=contract.site_id,
        contract_id=contract.id,
        contractor_id=contract.contractor_id,
        supplier_invoice_no="FOREIGN-1",
        currency="USD",
    )
    db.add(foreign_invoice)
    db.flush()
    db.add(
        ReconciliationRun(
            id=pilot["id"]("cross-run"),
            org_id=pilot["org"],
            site_id=pilot["site"],
            invoice_id=foreign_invoice.id,
            created_by=pilot["users"]["ap_analyst"],
            status="running",
            version=1,
        )
    )
    with pytest.raises(IntegrityError) as caught:
        db.flush()
    assert "fk_runs_invoice_org" in str(caught.value)
