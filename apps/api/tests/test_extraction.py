"""Extraction from positioned tokens, real PDFs, real OCR and mapping hints."""

import shutil
from pathlib import Path

import pytest

from app.config import settings
from app.extraction import (
    ExtractionError,
    Token,
    extract_document,
    image_dimensions,
    suggest_mapping,
    tokens_to_table,
)

REPO = Path(__file__).resolve().parents[3]
INVOICE_COLUMNS = (
    "supplier_invoice_no",
    "work_reference",
    "work_code",
    "quantity",
    "service_date",
    "unit",
    "unit_price",
)


def test_tokens_become_a_header_and_rows():
    tokens = [
        Token("Hours", 10, 10),
        Token("Rate", 100, 10),
        Token("160", 12, 30),
        Token("250", 98, 31),
        Token("145", 10, 50),
        Token("240", 100, 50),
    ]
    headers, rows = tokens_to_table(tokens)
    assert headers == ["Hours", "Rate"]
    assert rows == [["160", "250"], ["145", "240"]]


def test_first_numeric_row_is_data_not_a_header():
    tokens = [
        Token("100", 10, 10),
        Token("200", 100, 10),
        Token("300", 10, 30),
        Token("400", 100, 30),
    ]
    headers, rows = tokens_to_table(tokens)
    assert headers == ["col_1", "col_2"]
    assert rows == [["100", "200"], ["300", "400"]]


def test_duplicate_header_cells_are_made_unique():
    tokens = [
        Token("Rate", 10, 10),
        Token("Rate", 100, 10),
        Token("1", 10, 30),
        Token("2", 100, 30),
    ]
    headers, _ = tokens_to_table(tokens)
    assert headers == ["Rate", "Rate_2"]


def test_nearby_x_positions_share_a_column():
    tokens = [
        Token("A", 10, 10),
        Token("B", 20, 10),
        Token("C", 200, 10),
        Token("1", 10, 30),
        Token("2", 200, 30),
    ]
    headers, rows = tokens_to_table(tokens, column_gap=30)
    assert headers == ["A B", "C"]
    assert rows == [["1", "2"]]


def test_invalid_magic_bytes_are_rejected():
    with pytest.raises(ExtractionError):
        extract_document("photo.png", b"not really a png")


def test_text_pdf_extracts_a_table():
    data = (REPO / "docs" / "pitch" / "mineassure-samad-send.pdf").read_bytes()
    table = extract_document("send.pdf", data)
    assert table.engine == "pypdf-text"
    assert table.page_count == 10
    assert table.rows
    assert table.headers


@pytest.mark.skipif(
    shutil.which("tesseract") is None and settings.tesseract_path is None,
    reason="Tesseract is not installed",
)
def test_real_ocr_on_a_committed_screenshot():
    data = (REPO / "docs" / "screenshots" / "overview-desktop.png").read_bytes()
    table = extract_document("overview.png", data)
    assert table.engine == "tesseract-ocr"
    assert table.rows
    assert table.confidence is not None and table.confidence >= 0


def test_mapping_suggestions_are_named_and_not_reused():
    headers = [
        "Invoice Number",
        "Work Code",
        "Shift Ref",
        "Hours",
        "UOM",
        "Rate",
        "Date",
    ]
    suggestions = suggest_mapping(headers, INVOICE_COLUMNS)
    assert suggestions["supplier_invoice_no"] == "Invoice Number"
    assert suggestions["work_code"] == "Work Code"
    assert suggestions["work_reference"] == "Shift Ref"
    assert suggestions["quantity"] == "Hours"
    assert suggestions["unit"] == "UOM"
    assert suggestions["unit_price"] == "Rate"
    assert suggestions["service_date"] == "Date"
    used = [value for value in suggestions.values() if value]
    assert len(used) == len(set(used))


def test_mapping_suggestions_leave_unknown_fields_empty():
    suggestions = suggest_mapping(["alpha", "beta"], ("quantity", "unit_price"))
    assert suggestions == {"quantity": None, "unit_price": None}


def _png(width: int, height: int) -> bytes:
    return (
        b"\x89PNG\r\n\x1a\n"
        + b"\x00\x00\x00\r"
        + b"IHDR"
        + width.to_bytes(4, "big")
        + height.to_bytes(4, "big")
    )


def test_png_dimensions_are_read_from_the_header():
    assert image_dimensions(".png", _png(100, 50)) == (100, 50)


def test_jpeg_dimensions_are_read_from_the_sof_marker():
    jpeg = (
        b"\xff\xd8"
        + b"\xff\xc0"
        + (17).to_bytes(2, "big")
        + b"\x08"
        + (300).to_bytes(2, "big")
        + (400).to_bytes(2, "big")
        + b"\x03"
        + b"\x00" * 9
    )
    assert image_dimensions(".jpg", jpeg) == (400, 300)


def test_tiff_dimensions_are_read_from_the_directory():
    entries = ((256, 640), (257, 480))
    tiff = b"II*\x00" + (8).to_bytes(4, "little") + (len(entries)).to_bytes(2, "little")
    for tag, value in entries:
        tiff += (
            tag.to_bytes(2, "little")
            + (3).to_bytes(2, "little")
            + (1).to_bytes(4, "little")
            + value.to_bytes(2, "little")
            + b"\x00\x00"
        )
    tiff += b"\x00\x00\x00\x00"
    assert image_dimensions(".tif", tiff) == (640, 480)


def test_oversized_image_is_refused_before_ocr():
    with pytest.raises(ExtractionError, match="processing limit"):
        extract_document("huge.png", _png(20000, 20000))


def test_scanned_pdf_is_rendered_and_ocred():
    import io

    from pypdf import PdfReader, PdfWriter

    reader = PdfReader(REPO / "InfoPacket.pdf")
    writer = PdfWriter()
    writer.add_page(reader.pages[0])
    buffer = io.BytesIO()
    writer.write(buffer)
    table = extract_document("scanned.pdf", buffer.getvalue())
    assert table.engine == "pypdfium2+tesseract-ocr"
    assert table.page_count == 1
    assert table.rows
