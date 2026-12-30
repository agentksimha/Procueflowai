from decimal import Decimal

import pymupdf
import pytest
from docx import Document
from openpyxl import Workbook
from pydantic import ValidationError

from app.ingestion.parsers import IngestionError, parse_document
from app.schemas.documents import Invoice, PurchaseOrder
from app.services.reconciliation import reconcile

LINE = {"sku": "A", "quantity": "10", "unit_price": "5.00"}
PO = dict(po_number="P1", vendor="Acme", order_date="2026-01-01", currency="INR",
          total="50.00", line_items=[LINE])
INV = dict(invoice_number="I1", po_number="P1", vendor="acme", invoice_date="2026-01-02",
           currency="INR", subtotal="50.00", tax="9.00", total="59.00", line_items=[LINE])


def run(**changes):
    return reconcile(Invoice(**{**INV, **changes}), PurchaseOrder(**PO))


def codes(result):
    return {d["code"] for d in result["discrepancies"]}


def test_pdf(tmp_path):
    pdf = pymupdf.open()
    pdf.new_page().insert_text((72, 72), "hello")
    pdf.save(tmp_path / "a.pdf")
    assert "[page 1]\nhello" in parse_document(tmp_path / "a.pdf").text


def test_blank_pdf_flagged_for_ocr(tmp_path):
    pdf = pymupdf.open()
    pdf.new_page()
    pdf.save(tmp_path / "a.pdf")
    assert parse_document(tmp_path / "a.pdf").metadata["pages_needing_ocr"] == [1]


def test_docx(tmp_path):
    doc = Document()
    doc.add_paragraph("hello")
    doc.save(tmp_path / "a.docx")
    assert parse_document(tmp_path / "a.docx").text == "hello"


def test_xlsx(tmp_path):
    book = Workbook()
    book.active["A1"] = 7
    book.save(tmp_path / "a.xlsx")
    assert "A1=7" in parse_document(tmp_path / "a.xlsx").text


@pytest.mark.parametrize("name,data", [("a.txt", b"x"), ("a.pdf", b""), ("a.pdf", b"junk"),
                                       ("a.docx", b"junk"), ("a.xlsx", b"junk")])
def test_bad_files(tmp_path, name, data):
    (tmp_path / name).write_bytes(data)
    with pytest.raises(IngestionError):
        parse_document(tmp_path / name)


@pytest.mark.parametrize("bad", [{"currency": "rupees"}, {"total": "-1"}, {"line_items": []},
                                 {"due_date": "2025-01-01"}, {"surprise": 1}])
def test_invalid_schema(bad):
    with pytest.raises(ValidationError):
        Invoice(**{**INV, **bad})


def test_match():
    assert run()["status"] == "matched"


def test_price_variance():
    r = run(subtotal="60", total="69", line_items=[{**LINE, "unit_price": "6"}])
    assert codes(r) == {"price_variance", "subtotal_over_po_total"}


def test_split_lines_cannot_exceed_quantity():
    r = run(line_items=[LINE, LINE], subtotal="100", total="109")
    assert "quantity_over_po" in codes(r)


def test_bad_arithmetic_currency_and_unknown_item():
    r = run(currency="USD", total="60", line_items=[{**LINE, "sku": "Z"}])
    assert codes(r) == {"currency_mismatch", "total_error", "item_not_on_po"}
