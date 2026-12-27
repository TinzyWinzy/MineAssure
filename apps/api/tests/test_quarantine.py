"""Fail-closed quarantine. No scanner means no extraction claim."""

import subprocess
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings, settings
from app.quarantine import (
    CLEAN,
    ERROR,
    INFECTED,
    NOT_APPLICABLE,
    UNSCANNED,
    ClamAvScanner,
    DocumentQuarantined,
    WindowsDefenderScanner,
    clearance,
    quarantine,
)


class Completed:
    def __init__(self, returncode, stdout="", stderr=""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def test_non_document_is_not_applicable():
    assert quarantine("invoice.csv", b"a,b").status == NOT_APPLICABLE


def test_no_scanner_is_unscanned_and_blocks(monkeypatch):
    monkeypatch.setattr(settings, "malware_scanner", "none")
    monkeypatch.setattr(settings, "allow_unscanned_documents", False)
    assert quarantine("a.pdf", b"%PDF-1.4").status == UNSCANNED
    with pytest.raises(DocumentQuarantined) as caught:
        clearance("a.pdf", b"%PDF-1.4")
    assert caught.value.verdict.status == UNSCANNED


def test_dev_flag_allows_unscanned_but_never_relabels_it_clean(monkeypatch):
    monkeypatch.setattr(settings, "malware_scanner", "none")
    monkeypatch.setattr(settings, "allow_unscanned_documents", True)
    verdict = clearance("a.pdf", b"%PDF-1.4")
    assert verdict.status == UNSCANNED
    assert verdict.engine == "none"


def test_production_rejects_the_unscanned_flag():
    common = {
        "environment": "production",
        "secret_key": "session-secret-value-long-enough-for-hs256",
        "signing_key_secret": "independent-signing-secret-32-bytes",
        "metrics_token": "operator-metrics-token-long-enough-32",
        "database_url": "postgresql+psycopg://user:pass@db.example/mineassure",
    }
    with pytest.raises(ValidationError):
        Settings(**common, allow_unscanned_documents=True)
    assert Settings(**common).allow_unscanned_documents is False


@pytest.mark.parametrize("returncode,expected", [(0, CLEAN), (2, ERROR)])
def test_clamav_exit_codes(returncode, expected):
    scanner = ClamAvScanner("clamscan", runner=lambda *a, **k: Completed(returncode))
    assert scanner.scan("x.pdf", b"%PDF-1.4").status == expected


def test_clamav_infected_parses_the_signature():
    output = "C:\\tmp\\x.pdf: Win.Test.EICAR_HDB-1 FOUND"
    scanner = ClamAvScanner(
        "clamscan", runner=lambda *a, **k: Completed(1, stdout=output)
    )
    verdict = scanner.scan("x.pdf", b"%PDF-1.4")
    assert verdict.status == INFECTED
    assert verdict.signature == "Win.Test.EICAR_HDB-1"


def test_clamav_timeout_is_an_error():
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="clamscan", timeout=30)

    scanner = ClamAvScanner("clamscan", runner=timeout)
    assert scanner.scan("x.pdf", b"%PDF-1.4").status == ERROR


def test_infected_document_blocks_extraction(monkeypatch):
    scanner = ClamAvScanner(
        "clamscan", runner=lambda *a, **k: Completed(1, stdout="x.pdf: EICAR FOUND")
    )
    monkeypatch.setattr("app.quarantine.configured_scanner", lambda: scanner)
    with pytest.raises(DocumentQuarantined) as caught:
        clearance("x.pdf", b"%PDF-1.4")
    assert caught.value.verdict.status == INFECTED


def test_defender_exit_codes():
    scanner = WindowsDefenderScanner(
        "MpCmdRun.exe", runner=lambda *a, **k: Completed(0)
    )
    assert scanner.scan("x.pdf", b"%PDF-1.4").status == CLEAN

    threat = "Threat                  : Virus:DOS/EICAR_Test_File"
    scanner = WindowsDefenderScanner(
        "MpCmdRun.exe", runner=lambda *a, **k: Completed(2, stdout=threat)
    )
    verdict = scanner.scan("x.pdf", b"%PDF-1.4")
    assert verdict.status == INFECTED
    assert verdict.signature == "Virus:DOS/EICAR_Test_File"

    scanner = WindowsDefenderScanner(
        "MpCmdRun.exe", runner=lambda *a, **k: Completed(5, stderr="failed")
    )
    assert scanner.scan("x.pdf", b"%PDF-1.4").status == ERROR


DEFENDER = Path(
    r"C:\ProgramData\Microsoft\Windows Defender\Platform\CurrentVersion\MpCmdRun.exe"
)


@pytest.mark.skipif(
    not DEFENDER.exists(),
    reason="Windows Defender CLI is not available",
)
def test_real_windows_defender_scan():
    scanner = WindowsDefenderScanner(str(DEFENDER))
    assert scanner.scan("clean.txt", b"synthetic clean file").status == CLEAN
    # Split so an antivirus scanning the repository does not match the file.
    eicar = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"
    verdict = scanner.scan("eicar.txt", eicar)
    assert verdict.status == INFECTED
    assert verdict.signature
