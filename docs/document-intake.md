# Document intake, quarantine, extraction and mapping

Date 2026-12-13. Owner Nexus Agronomics. Status, implemented and verified locally, synthetic data only.

## The chain

A document reaches the engine only through this order.

1. **Quarantine.** The bytes are scanned or the document is refused.
2. **Extraction.** PDF text or OCR becomes a table of positioned words.
3. **Mapping.** A human maps source columns to the required fields, with deterministic suggestions.
4. **Validation.** Each row is parsed into typed fields. Bad rows are rejected with row and field errors.
5. **Commit.** Only normalized rows create evidence or invoice records, and only then does reconciliation see them.

Each stage can stop the document, and each stop is recorded. The mapping and validation stages already existed for CSV and XLSX. Extraction is now an additional source for those same stages, so the OCR path inherits the proven validation, atomic commit, lineage and purge behaviour instead of getting a parallel, weaker one.

## Quarantine, fail closed

No malware scanner is bundled. When none is configured the verdict is `unscanned`, and an unscanned document is refused. A development flag, `ALLOW_UNSCANNED_DOCUMENTS`, permits it for synthetic demonstrations only, and configuration rejects that flag in production. The flag never relabels the document as clean, the recorded verdict still says `unscanned`.

Two engines can be configured. `MALWARE_SCANNER=clamav` uses `clamscan`, exit 0 clean, exit 1 infected with the parsed signature, anything else an error that blocks. `MALWARE_SCANNER=defender` uses the Windows Defender command line, exit 0 clean, exit 2 threat with the parsed threat name, anything else an error that blocks. The Defender adapter is exercised for real on this host against a clean file and the EICAR test file. The ClamAV adapter is tested with a fake runner only, because no ClamAV engine is installed here. The verdict, engine, signature and time are stored on the import batch and returned by the API.

This gate is about file safety. Row-level quarantine is the existing validation step, where malformed rows are rejected with precise errors and never reach the engine.

## Extraction

- **Text PDFs** are read with pypdf, capturing the text matrix so each text run keeps an x and y position. Page count is capped at 50 and the file at 2 MiB.
- **Scanned PDFs** are rendered page by page with pdfium at a bounded DPI and then OCRed with Tesseract. Rendering is capped by page count and by a pixel budget per page, so a crafted page size cannot force unbounded memory.
- **Images** are read with Tesseract 5 through its TSV output, which gives a box and confidence for every word. Supported types are PNG, JPEG and TIFF, checked by magic bytes, and dimensions are read from the headers without decoding pixels so an oversized or decompression-bomb style image is refused before OCR starts. The limits are 10000 pixels per side and 40 million pixels total by default.
- Positioned words become rows and columns by clustering y and x coordinates. The first row becomes the header when it holds no numbers.
- Tesseract runs with a timeout, a bounded output size, a single thread and no shell. Its output is decoded as UTF-8 with replacement, after a Windows locale decode failure was caught by a test.

The output is a proposal. OCR on a real invoice is imperfect, so the table is previewed and a human confirms the mapping before anything is committed.

## Column mapping

`mapping_suggestions` proposes a source column for each required field from header aliases, for example Hours to quantity and Rate to unit price. Suggestions are deterministic, never reuse a source column, and do not submit anything. A wrong suggestion is corrected by the human, and a wrong mapping is still caught by validation, which is why the suggestion is a convenience and the typed row check is the gate.

## What is verified and what is not

Verified in this session. 28 document tests over quarantine verdicts, ClamAV exit code mapping with a fake runner, a real Windows Defender scan of a clean file and the EICAR test file, production rejection of the unscanned flag, token to table layout, header detection, real PDF extraction on a committed 10 page document, scanned PDF rendering and OCR on a page of a committed scanned document, real OCR on a committed screenshot, image dimension parsing and oversize refusal, OCR word error rate of **0.0** on a clean rendered table, mapping suggestions, and the full API path staging a PDF with the quarantine verdict recorded.

Not verified and not claimed.

- OCR accuracy on real contractor invoices, which needs a labeled document sample. The 0.0 rate is a clean synthetic render, a floor and not an estimate for a scanned invoice.
- ClamAV against a real engine, because it is not installed on this host. The Windows Defender adapter is the one exercised for real.
- Tesseract and pdfium hardening against hostile documents. Magic bytes, size, page, pixel and time limits bound the damage, but both engines parse untrusted input and full sandboxing is an OS-level control.
- Table inference on dense invoices. The layout heuristic is a proposal, and the human mapping step is the compensating control.
