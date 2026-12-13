"""Document extraction that feeds the existing mapping and validation path.

Supported sources, none simulated. Text PDFs are read with pypdf,
capturing the text matrix so words keep a position. Scanned PDFs are
rendered page by page with pdfium and then OCRed. Images are read with
the system Tesseract through its TSV output, which carries a box and a
confidence for every word. Every source produces positioned tokens, and
one shared layout function turns tokens into a table.

The table is then handled exactly like a CSV upload. A human maps its
columns to the required fields, validation rejects bad rows, and only
normalized rows reach the engine. Extraction proposes, mapping confirms,
validation gates. That split matters because OCR of a real invoice is
imperfect, and a silent best guess would put wrong numbers in front of an
approver.

PDF rendering is a parser for hostile input. It only runs after the
quarantine gate in the ingestion router, and the deployment decides
whether a document may be processed at all.
"""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

from app.config import settings

MAX_COLUMNS = 32
MAX_OCR_OUTPUT = 5_000_000


class ExtractionError(ValueError):
    """The document could not be turned into a table."""


@dataclass(frozen=True)
class Token:
    text: str
    x: float
    y: float
    page: int = 1
    confidence: float | None = None


@dataclass(frozen=True)
class ExtractedTable:
    headers: list[str]
    rows: list[list[str]]
    source_rows: list[int]
    engine: str
    confidence: float | None = None
    page_count: int = 1
    sheet: str | None = None
    notes: tuple[str, ...] = field(default_factory=tuple)


def _is_number(text: str) -> bool:
    try:
        Decimal(text.replace(",", "").strip())
    except (InvalidOperation, AttributeError):
        return False
    return True


def _unique_headers(cells: list[str]) -> list[str]:
    headers: list[str] = []
    seen: dict[str, int] = {}
    for index, cell in enumerate(cells):
        name = " ".join(cell.split()) or f"col_{index + 1}"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 1
        headers.append(name)
    return headers[:MAX_COLUMNS]


def _split_header(table: list[list[str]]) -> tuple[list[str], list[list[str]]]:
    if not table:
        return [], []
    first = [cell for cell in table[0] if cell]
    if len(first) >= 2 and sum(_is_number(cell) for cell in first) == 0:
        return _unique_headers(table[0]), table[1:]
    return _unique_headers([""] * len(table[0])), table


def tokens_to_table(
    tokens: list[Token],
    *,
    row_tolerance: float = 4.0,
    column_gap: float = 24.0,
) -> tuple[list[str], list[list[str]]]:
    """Infer columns from x positions and rows from y positions.

    The result is a proposal for a human to map, not a parsed invoice.
    Tokens whose x values fall within ``column_gap`` of each other share a
    column, and tokens whose y values fall within ``row_tolerance`` share
    a row.
    """
    usable = [token for token in tokens if token.text.strip()]
    if not usable:
        return [], []

    xs = sorted(token.x for token in usable)
    clusters: list[list[float]] = []
    for x in xs:
        if not clusters or x - clusters[-1][-1] > column_gap:
            clusters.append([x])
        else:
            clusters[-1].append(x)
    centers = [sum(cluster) / len(cluster) for cluster in clusters]

    ordered = sorted(usable, key=lambda token: (token.page, token.y, token.x))
    lines: list[list[Token]] = []
    for token in ordered:
        if (
            lines
            and lines[-1][0].page == token.page
            and abs(lines[-1][0].y - token.y) <= row_tolerance
        ):
            lines[-1].append(token)
        else:
            lines.append([token])

    table: list[list[str]] = []
    for line in lines:
        cells = [""] * len(centers)
        for token in sorted(line, key=lambda token: token.x):
            index = min(range(len(centers)), key=lambda i: abs(centers[i] - token.x))
            cells[index] = (cells[index] + " " + token.text).strip()
        table.append(cells)

    keep = [i for i in range(len(centers)) if any(row[i] for row in table)]
    table = [[row[i] for i in keep] for row in table if any(row)]
    headers, rows = _split_header(table)
    return headers, rows


def _pdf_page_tokens(data: bytes) -> tuple[list[Token], int]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - declared dependency
        raise ExtractionError("PDF support is not installed") from exc
    try:
        reader = PdfReader(io.BytesIO(data))
    except Exception as exc:
        raise ExtractionError("Invalid PDF: " + str(exc)[:200]) from exc
    if reader.is_encrypted:
        try:
            if reader.decrypt("") == 0:
                raise ExtractionError("Encrypted PDFs are not supported")
        except Exception as exc:
            raise ExtractionError("Encrypted PDFs are not supported") from exc
    pages = len(reader.pages)
    if pages > settings.max_document_pages:
        raise ExtractionError(
            f"PDF has {pages} pages, limit is {settings.max_document_pages}"
        )
    tokens: list[Token] = []

    def collect(number: int):
        def visitor(text, cm, tm, font_dict, font_size):
            cleaned = " ".join(text.split())
            if cleaned:
                # PDF user space grows upward, row grouping assumes downward.
                tokens.append(
                    Token(cleaned, x=float(tm[4]), y=-float(tm[5]), page=number)
                )

        return visitor

    for number, page in enumerate(reader.pages, 1):
        try:
            page.extract_text(visitor_text=collect(number))
        except Exception as exc:
            raise ExtractionError(
                f"PDF page {number} could not be read: {str(exc)[:200]}"
            ) from exc
    return tokens, pages


def _render_and_ocr_pdf(data: bytes, pages: int) -> list[Token]:
    try:
        import pypdfium2 as pdfium
    except ImportError as exc:  # pragma: no cover - declared dependency
        raise ExtractionError(
            "Scanned PDF needs a page renderer and pypdfium2 is not installed"
        ) from exc
    try:
        document = pdfium.PdfDocument(io.BytesIO(data))
    except Exception as exc:
        raise ExtractionError("PDF could not be rendered: " + str(exc)[:200]) from exc
    tokens: list[Token] = []
    try:
        scale = settings.pdf_render_dpi / 72
        for number in range(min(pages, len(document))):
            page = document[number]
            width, height = page.get_size()
            if (width * scale) * (height * scale) > settings.max_image_pixels:
                raise ExtractionError(
                    f"Rendered page {number + 1} exceeds the image pixel limit"
                )
            bitmap = page.render(scale=scale)
            image = bitmap.to_pil()
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            tokens.extend(_ocr_tokens(buffer.getvalue(), ".png", page=number + 1))
    finally:
        document.close()
    return tokens


_IMAGE_MAGIC = {
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".tif": (b"II*\x00", b"MM\x00*"),
    ".tiff": (b"II*\x00", b"MM\x00*"),
}


def _check_magic(suffix: str, data: bytes) -> None:
    if suffix == ".pdf":
        if b"%PDF-" not in data[:1024]:
            raise ExtractionError("File does not start with a PDF header")
        return
    signatures = _IMAGE_MAGIC.get(suffix)
    if signatures and not any(data.startswith(sig) for sig in signatures):
        raise ExtractionError(f"File content is not a valid {suffix} image")


def _png_dimensions(data: bytes) -> tuple[int, int]:
    if len(data) < 24 or data[12:16] != b"IHDR":
        raise ExtractionError("PNG header is incomplete")
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def _jpeg_dimensions(data: bytes) -> tuple[int, int]:
    index = 2
    while index + 9 < len(data):
        if data[index] != 0xFF:
            index += 1
            continue
        marker = data[index + 1]
        index += 2
        if marker in (0xD8, 0xD9) or 0xD0 <= marker <= 0xD7:
            continue
        length = int.from_bytes(data[index : index + 2], "big")
        if marker in (
            0xC0,
            0xC1,
            0xC2,
            0xC3,
            0xC5,
            0xC6,
            0xC7,
            0xC9,
            0xCA,
            0xCB,
            0xCD,
            0xCE,
            0xCF,
        ):
            height = int.from_bytes(data[index + 3 : index + 5], "big")
            width = int.from_bytes(data[index + 5 : index + 7], "big")
            return width, height
        if length < 2:
            break
        index += length
    raise ExtractionError("JPEG dimensions could not be read")


def _tiff_dimensions(data: bytes) -> tuple[int, int]:
    if len(data) < 8:
        raise ExtractionError("TIFF header is incomplete")
    order = data[:2]
    if order == b"II":
        byte_order = "little"
    elif order == b"MM":
        byte_order = "big"
    else:
        raise ExtractionError("TIFF byte order is invalid")
    offset = int.from_bytes(data[4:8], byte_order)
    if offset + 2 > len(data):
        raise ExtractionError("TIFF directory is out of range")
    count = int.from_bytes(data[offset : offset + 2], byte_order)
    width = height = None
    for entry_index in range(count):
        entry = offset + 2 + entry_index * 12
        if entry + 12 > len(data):
            raise ExtractionError("TIFF directory entry is out of range")
        tag = int.from_bytes(data[entry : entry + 2], byte_order)
        kind = int.from_bytes(data[entry + 2 : entry + 4], byte_order)
        if tag not in (256, 257):
            continue
        if kind == 3:  # SHORT
            value = int.from_bytes(data[entry + 8 : entry + 10], byte_order)
        elif kind == 4:  # LONG
            value = int.from_bytes(data[entry + 8 : entry + 12], byte_order)
        else:
            continue
        if tag == 256:
            width = value
        else:
            height = value
    if not width or not height:
        raise ExtractionError("TIFF dimensions could not be read")
    return width, height


def image_dimensions(suffix: str, data: bytes) -> tuple[int, int]:
    """Read image dimensions from headers without decoding pixels."""
    suffix = suffix.lower()
    if suffix == ".png":
        return _png_dimensions(data)
    if suffix in (".jpg", ".jpeg"):
        return _jpeg_dimensions(data)
    if suffix in (".tif", ".tiff"):
        return _tiff_dimensions(data)
    raise ExtractionError(f"{suffix} is not a supported image type")


def _check_dimensions(suffix: str, data: bytes) -> None:
    if suffix == ".pdf":
        return
    width, height = image_dimensions(suffix, data)
    if (
        width > settings.max_image_dimension
        or height > settings.max_image_dimension
        or width * height > settings.max_image_pixels
    ):
        raise ExtractionError(f"Image is {width}x{height}, above the processing limit")


def _ocr_tokens(data: bytes, suffix: str, page: int = 1) -> list[Token]:
    executable = settings.tesseract_path or shutil.which("tesseract")
    if not executable:
        raise ExtractionError("OCR engine is not available on this host")
    with tempfile.TemporaryDirectory(prefix="mineassure-ocr-") as folder:
        path = Path(folder) / f"upload{suffix}"
        path.write_bytes(data)
        try:
            completed = subprocess.run(
                [executable, str(path), "stdout", "--psm", "6", "tsv"],
                check=False,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=settings.ocr_timeout_seconds,
                shell=False,
                env={**os.environ, "OMP_THREAD_LIMIT": "1"},
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise ExtractionError("OCR engine failed: " + str(exc)[:200]) from exc
    if completed.returncode != 0:
        raise ExtractionError("OCR engine failed: " + (completed.stderr or "")[:200])
    if len(completed.stdout) > MAX_OCR_OUTPUT:
        raise ExtractionError("OCR output exceeded the processing limit")
    tokens: list[Token] = []
    for line in completed.stdout.splitlines()[1:]:
        parts = line.split("\t")
        if len(parts) < 12 or parts[0] != "5":
            continue
        text = parts[11].strip()
        if not text:
            continue
        try:
            confidence = float(parts[10])
            left, top = float(parts[6]), float(parts[7])
        except ValueError:
            continue
        if confidence < 0:
            continue
        tokens.append(Token(text, x=left, y=top, page=page, confidence=confidence))
    return tokens


def extract_document(filename: str, data: bytes) -> ExtractedTable:
    """Turn a PDF or image into a proposed table. Raises ExtractionError."""
    suffix = Path(filename).suffix.lower()
    _check_magic(suffix, data)
    _check_dimensions(suffix, data)
    notes: list[str] = []
    if suffix == ".pdf":
        tokens, pages = _pdf_page_tokens(data)
        engine = "pypdf-text"
        if not tokens:
            tokens = _render_and_ocr_pdf(data, pages)
            engine = "pypdfium2+tesseract-ocr"
            notes.append("Scanned PDF, OCR output is a proposal and needs review")
    elif suffix in _IMAGE_MAGIC:
        tokens = _ocr_tokens(data, suffix)
        pages = 1
        engine = "tesseract-ocr"
        notes.append("OCR output is a proposal and needs human review")
    else:
        raise ExtractionError("Upload a PDF, PNG, JPEG or TIFF document")
    if not tokens:
        raise ExtractionError("No readable text could be extracted from the document")
    headers, rows = tokens_to_table(tokens)
    if not rows:
        raise ExtractionError("No tabular text could be extracted from the document")
    confidences = [t.confidence for t in tokens if t.confidence is not None]
    return ExtractedTable(
        headers=headers,
        rows=rows,
        source_rows=list(range(1, len(rows) + 1)),
        engine=engine,
        confidence=round(sum(confidences) / len(confidences), 2)
        if confidences
        else None,
        page_count=pages,
        notes=tuple(notes),
    )


ALIASES = {
    "supplier_invoice_no": (
        "supplier invoice",
        "invoice no",
        "invoice number",
        "inv no",
    ),
    "work_code": ("work code", "activity code", "task code", "code"),
    "work_reference": ("work reference", "shift", "ticket", "job reference"),
    "service_date": ("service date", "date", "work date"),
    "quantity": ("quantity", "qty", "hours", "units", "tonnes", "metres"),
    "unit": ("unit", "uom", "measure"),
    "unit_price": ("unit price", "rate", "price"),
}


def _normalise(text: str) -> str:
    return " ".join(
        "".join(char if char.isalnum() else " " for char in text.lower()).split()
    )


def suggest_mapping(
    headers: list[str], required_columns: tuple[str, ...]
) -> dict[str, str | None]:
    """Propose a source column for each required field.

    Suggestions are deterministic and never reuse a source column. They
    are shown in the mapping step and do not bypass it. A wrong suggestion
    is corrected by the human, and a wrong mapping is still caught by
    validation.
    """
    normalized = {header: _normalise(header) for header in headers}
    suggestions: dict[str, str | None] = {}
    used: set[str] = set()
    for column in required_columns:
        best: tuple[int, str] | None = None
        for header, name in normalized.items():
            if header in used or not name:
                continue
            score = 0
            for alias in ALIASES.get(column, (column.replace("_", " "),)):
                alias_name = _normalise(alias)
                if name == alias_name:
                    score = max(score, 100)
                elif alias_name in name or name in alias_name:
                    score = max(score, 50)
            if score and (best is None or score > best[0]):
                best = (score, header)
        if best:
            suggestions[column] = best[1]
            used.add(best[1])
        else:
            suggestions[column] = None
    return suggestions
