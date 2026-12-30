from pathlib import Path

import pymupdf
from docx import Document
from openpyxl import load_workbook

from app.schemas.documents import ParsedDocument


class IngestionError(ValueError):
    pass


def _pdf(path):
    with pymupdf.open(path, filetype="pdf") as doc:
        if doc.needs_pass:
            raise IngestionError("PDF is password-protected")
        pages = [p.get_text().strip() for p in doc]
        confidence = {}
        for i, page in enumerate(doc):
            if pages[i] or i >= 20:  # OCR cap
                continue
            try:
                from app.ingestion.ocr import ocr_page
                pages[i], score = ocr_page(page)
            except Exception:
                continue  # no OCR available: page stays flagged
            if pages[i]:
                confidence[i + 1] = round(score, 1)
    text = "\n\n".join(f"[page {i}]\n{t}" for i, t in enumerate(pages, 1) if t)
    empty = [i for i, t in enumerate(pages, 1) if not t]
    return text, len(pages), {"pages": pages, "pages_needing_ocr": empty, "ocr_confidence": confidence}


def _docx(path):
    doc = Document(path)
    parts = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    return "\n".join(parts), None, {}


def _xlsx(path):
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        parts, has_data = [], False
        for sheet in book.worksheets:
            parts.append(f"[sheet {sheet.title}]")
            for row in sheet.iter_rows():
                cells = [f"{c.coordinate}={c.value}" for c in row if c.value is not None]
                if cells:
                    has_data = True
                    parts.append(" | ".join(cells))
        text = "\n".join(parts) if has_data else ""
        return text, len(book.sheetnames), {"sheets": book.sheetnames}
    finally:
        book.close()


PARSERS = {".pdf": _pdf, ".docx": _docx, ".xlsx": _xlsx}


def parse_document(path, max_bytes: int = 20 * 1024 * 1024) -> ParsedDocument:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix not in PARSERS:
        raise IngestionError(f"Unsupported format '{suffix}'. Use PDF, DOCX or XLSX.")
    if not path.is_file():
        raise IngestionError(f"File not found: {path.name}")
    size = path.stat().st_size
    if size == 0:
        raise IngestionError("File is empty")
    if size > max_bytes:
        raise IngestionError("File exceeds the size limit")
    try:
        text, pages, meta = PARSERS[suffix](path)
    except IngestionError:
        raise
    except Exception as exc:
        raise IngestionError(f"Could not read {suffix[1:].upper()}: file may be corrupt") from exc
    # A scanned PDF has pages but no text: keep it so OCR can handle it later.
    if not text and not meta.get("pages_needing_ocr"):
        raise IngestionError("Document has no content")
    return ParsedDocument(filename=path.name, file_type=suffix[1:], text=text,
                          page_count=pages, metadata=meta)
