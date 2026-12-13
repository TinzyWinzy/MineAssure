"""Document intake through the real API, quarantine to mapping."""

from pathlib import Path

from test_file_workflow import stage

from app.config import settings
from app.models import ImportBatch
from app.quarantine import ClamAvScanner

REPO = Path(__file__).resolve().parents[3]
PDF = (REPO / "docs" / "pitch" / "mineassure-samad-send.pdf").read_bytes()


def test_pdf_is_quarantined_extracted_and_offered_for_mapping(
    client, db, pilot, monkeypatch
):
    monkeypatch.setattr(settings, "allow_unscanned_documents", True)
    response = stage(client, pilot, PDF, kind="evidence", filename="pitch.pdf")
    assert response.status_code == 200, response.text
    body = response.json()
    # No scanner exists on this host, and the response says so instead of
    # presenting the file as clean.
    assert body["quarantine"]["status"] == "unscanned"
    assert body["extraction"]["engine"] == "pypdf-text"
    assert body["headers"] and body["row_count"] > 0
    assert "mapping_suggestions" in body
    assert db.query(ImportBatch).filter_by(id=body["id"]).count() == 1


def test_unscanned_document_is_refused_by_default(client, db, pilot, monkeypatch):
    monkeypatch.setattr(settings, "allow_unscanned_documents", False)
    response = stage(client, pilot, PDF, kind="evidence", filename="pitch.pdf")
    assert response.status_code == 422
    assert "unscanned" in response.json()["detail"]


def test_infected_document_is_refused_and_not_stored(client, db, pilot, monkeypatch):
    class Completed:
        returncode = 1
        stdout = "pitch.pdf: Win.Test.EICAR FOUND"
        stderr = ""

    scanner = ClamAvScanner("clamscan", runner=lambda *a, **k: Completed())
    monkeypatch.setattr("app.quarantine.configured_scanner", lambda: scanner)
    monkeypatch.setattr(settings, "allow_unscanned_documents", True)
    before = db.query(ImportBatch).count()
    response = stage(client, pilot, PDF, kind="evidence", filename="pitch.pdf")
    assert response.status_code == 422
    assert "infected" in response.json()["detail"]
    assert db.query(ImportBatch).count() == before
