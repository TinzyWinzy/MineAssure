"""Document quarantine gate, fail closed.

A document is only extracted when a configured scanner says it is
clean. With no scanner the verdict is ``unscanned``, which is refused in
production and refused everywhere unless ``ALLOW_UNSCANNED_DOCUMENTS``
is explicitly set for a synthetic demonstration. That flag is rejected
by configuration in production, so a misconfiguration cannot quietly
turn the gate off.

This module does not claim to scan when it does not. The earlier
``scan_status`` column was removed because it implied scanning that no
code performed. Now there is a writer, and the verdict says exactly
which engine produced it or that none exists.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from app.config import settings

DOCUMENT_SUFFIXES = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff"}

CLEAN = "clean"
INFECTED = "infected"
ERROR = "error"
UNSCANNED = "unscanned"
NOT_APPLICABLE = "not-applicable"


@dataclass(frozen=True)
class ScanVerdict:
    status: str
    engine: str
    detail: str = ""
    signature: str | None = None
    scanned_at: str | None = None

    def as_dict(self) -> dict:
        return {
            "status": self.status,
            "engine": self.engine,
            "detail": self.detail,
            "signature": self.signature,
            "scanned_at": self.scanned_at,
        }


class Scanner(Protocol):
    def scan(self, filename: str, data: bytes) -> ScanVerdict: ...


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


class ClamAvScanner:
    """clamscan adapter. Exit 0 clean, 1 infected, anything else error."""

    engine = "clamav"

    def __init__(
        self,
        executable: str,
        runner: Callable[..., subprocess.CompletedProcess] | None = None,
        timeout: int = 30,
    ) -> None:
        self.executable = executable
        self._runner = runner or subprocess.run
        self.timeout = timeout

    def scan(self, filename: str, data: bytes) -> ScanVerdict:
        with tempfile.TemporaryDirectory(prefix="mineassure-scan-") as folder:
            path = Path(folder) / (Path(filename).name or "upload")
            path.write_bytes(data)
            try:
                completed = self._runner(
                    [self.executable, "--no-summary", str(path)],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=self.timeout,
                    shell=False,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                return ScanVerdict(ERROR, self.engine, str(exc), scanned_at=_now())
        output = (completed.stdout or "") + (completed.stderr or "")
        if completed.returncode == 0:
            return ScanVerdict(CLEAN, self.engine, scanned_at=_now())
        if completed.returncode == 1:
            signature = next(
                (
                    line.split(":")[-1].strip().removesuffix("FOUND").strip()
                    for line in output.splitlines()
                    if line.strip().endswith("FOUND")
                ),
                "unknown",
            )
            return ScanVerdict(
                INFECTED, self.engine, "Malware signature found", signature, _now()
            )
        return ScanVerdict(ERROR, self.engine, output.strip()[:500], scanned_at=_now())


class WindowsDefenderScanner:
    """MpCmdRun adapter. Exit 0 clean, 2 threat, anything else error."""

    engine = "windows-defender"

    def __init__(
        self,
        executable: str,
        runner: Callable[..., subprocess.CompletedProcess] | None = None,
        timeout: int = 120,
    ) -> None:
        self.executable = executable
        self._runner = runner or subprocess.run
        self.timeout = timeout

    def scan(self, filename: str, data: bytes) -> ScanVerdict:
        with tempfile.TemporaryDirectory(prefix="mineassure-scan-") as folder:
            path = Path(folder) / (Path(filename).name or "upload")
            path.write_bytes(data)
            try:
                completed = self._runner(
                    [
                        self.executable,
                        "-Scan",
                        "-ScanType",
                        "3",
                        "-File",
                        str(path),
                        "-DisableRemediation",
                        "-Timeout",
                        str(self.timeout),
                    ],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=self.timeout + 30,
                    shell=False,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                return ScanVerdict(ERROR, self.engine, str(exc), scanned_at=_now())
        output = (completed.stdout or "") + (completed.stderr or "")
        if completed.returncode == 0:
            return ScanVerdict(CLEAN, self.engine, scanned_at=_now())
        if completed.returncode == 2:
            signature = next(
                (
                    line.split(":", 1)[1].strip()
                    for line in output.splitlines()
                    if line.strip().lower().startswith("threat")
                ),
                "unknown",
            )
            return ScanVerdict(
                INFECTED, self.engine, "Malware signature found", signature, _now()
            )
        return ScanVerdict(ERROR, self.engine, output.strip()[:500], scanned_at=_now())


def _defender_executable() -> str | None:
    if settings.defender_path:
        return settings.defender_path
    base = Path(r"C:\ProgramData\Microsoft\Windows Defender\Platform")
    current = base / "CurrentVersion" / "MpCmdRun.exe"
    if current.exists():
        return str(current)
    candidates = sorted(base.glob("*/MpCmdRun.exe")) if base.exists() else []
    return str(candidates[-1]) if candidates else None


def configured_scanner() -> Scanner | None:
    if settings.malware_scanner == "clamav":
        executable = settings.clamav_path or shutil.which("clamscan")
        if not executable:
            return None
        return ClamAvScanner(executable)
    if settings.malware_scanner == "defender":
        executable = _defender_executable()
        if not executable:
            return None
        return WindowsDefenderScanner(executable)
    return None


def is_document(filename: str) -> bool:
    return Path(filename).suffix.lower() in DOCUMENT_SUFFIXES


def quarantine(filename: str, data: bytes) -> ScanVerdict:
    """Scan a document, or report honestly that no scanner exists."""
    if not is_document(filename):
        return ScanVerdict(NOT_APPLICABLE, "none")
    scanner = configured_scanner()
    if scanner is None:
        return ScanVerdict(
            UNSCANNED,
            "none",
            "No malware scanner is configured for this deployment",
        )
    return scanner.scan(filename, data)


class DocumentQuarantined(Exception):
    def __init__(self, verdict: ScanVerdict) -> None:
        super().__init__(verdict.detail or verdict.status)
        self.verdict = verdict


def clearance(filename: str, data: bytes) -> ScanVerdict:
    """Return the verdict only when extraction is permitted.

    Raises DocumentQuarantined for an infected, errored or unscanned
    document. Unscanned is permitted only outside production and only
    with the explicit flag, and the caller still records the unscanned
    status rather than presenting the document as clean.
    """
    verdict = quarantine(filename, data)
    if verdict.status in (CLEAN, NOT_APPLICABLE):
        return verdict
    if verdict.status == UNSCANNED and settings.allow_unscanned_documents:
        return verdict
    raise DocumentQuarantined(verdict)
