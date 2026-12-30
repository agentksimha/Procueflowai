import shutil

import pymupdf
import pytest

from app.ingestion.parsers import parse_document
from app.services.pipeline import process
from evaluation.run import evaluate
from tests.test_extraction import INV, PO, Fake, doc


def test_routes_to_policy_on_discrepancy():
    r = process(doc(), doc(), Fake({**INV, "currency": "USD"}, PO), lambda q: ["clause"])
    assert r["trace"] == ["extract", "reconcile", "policy_lookup"]
    assert r["policy_evidence"] == ["clause"]


def test_routes_to_escalation():
    r = process(doc(), doc(), Fake({**INV, "total": None}, PO))
    assert r["trace"] == ["extract", "escalate"]


def test_rule_benchmark():
    assert evaluate(20)["f1"] == 1.0


@pytest.mark.skipif(not shutil.which("tesseract"), reason="Tesseract not installed")
def test_scanned_pdf_is_read(tmp_path):
    source = pymupdf.open()
    page = source.new_page()
    page.insert_text((72, 100), "INVOICE TOTAL 5200", fontsize=24)
    scan = pymupdf.open()
    scan.new_page().insert_image(page.rect, pixmap=page.get_pixmap(dpi=200))
    scan.save(tmp_path / "scan.pdf")
    parsed = parse_document(tmp_path / "scan.pdf")
    assert "5200" in parsed.text and parsed.metadata["ocr_confidence"]
