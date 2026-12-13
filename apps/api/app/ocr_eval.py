"""Word error rate for an OCR baseline against a labeled sample.

Accuracy is a number, not an impression. Word error rate is the edit
distance between the reference words and the OCR words, divided by the
reference word count, so a substitution, insertion and deletion each
cost one word. A labeled sample can come from a rendered fixture now and
from redacted real invoices later, and the same function scores both.
"""

from __future__ import annotations

import re

_WORD = re.compile(r"[A-Z0-9][A-Z0-9\-/.,]*")


def normalize_words(text: str) -> list[str]:
    return _WORD.findall(text.upper())


def word_error_rate(reference: str, hypothesis: str) -> float:
    """Levenshtein distance over word sequences, divided by reference length."""
    ref = normalize_words(reference)
    hyp = normalize_words(hypothesis)
    if not ref:
        raise ValueError("reference has no words to score against")
    previous = list(range(len(hyp) + 1))
    for i, ref_word in enumerate(ref, 1):
        current = [i]
        for j, hyp_word in enumerate(hyp, 1):
            current.append(
                min(
                    previous[j] + 1,  # deletion
                    current[j - 1] + 1,  # insertion
                    previous[j - 1] + (ref_word != hyp_word),  # substitution
                )
            )
        previous = current
    return previous[-1] / len(ref)
