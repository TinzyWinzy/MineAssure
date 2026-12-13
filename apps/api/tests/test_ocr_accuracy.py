"""OCR accuracy is measured, not asserted.

The fixture is a clean rendered table, which is the easiest case. It
proves the harness and gives a floor. A real scanned invoice is harder,
and the same word error rate function is what a labeled customer sample
would be scored with.
"""

import io
import shutil
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.config import settings
from app.extraction import _ocr_tokens
from app.ocr_eval import normalize_words, word_error_rate

FONT = Path("C:/Windows/Fonts/arial.ttf")
LINES = [
    "WORK CODE   HOURS   RATE",
    "EQ-HIRE     160     250",
    "EQ-HIRE     145     240",
    "HAUL         80     120",
]


def test_word_error_rate_known_values():
    assert word_error_rate("a b c", "a b c") == 0
    assert word_error_rate("a b c d", "a b x d") == 0.25
    assert word_error_rate("a b", "a b c") == 0.5
    assert word_error_rate("a b", "a") == 0.5
    assert normalize_words("EQ-HIRE 160") == ["EQ-HIRE", "160"]
    with pytest.raises(ValueError):
        word_error_rate("", "anything")


@pytest.mark.skipif(
    shutil.which("tesseract") is None and settings.tesseract_path is None,
    reason="Tesseract is not installed",
)
@pytest.mark.skipif(not FONT.exists(), reason="No TrueType font available")
def test_ocr_baseline_on_a_rendered_table():
    image = Image.new("RGB", (900, 340), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(str(FONT), 28)
    for index, text in enumerate(LINES):
        draw.text((30, 30 + index * 55), text, fill="black", font=font)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")

    tokens = _ocr_tokens(buffer.getvalue(), ".png")
    hypothesis = " ".join(
        token.text for token in sorted(tokens, key=lambda token: (token.y, token.x))
    )
    error = word_error_rate(" ".join(LINES), hypothesis)
    assert error <= 0.2, f"word error rate {error} for {hypothesis}"
