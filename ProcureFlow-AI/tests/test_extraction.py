import json

from app.schemas.documents import ParsedDocument
from app.services.pipeline import process

LINE = {"sku": "A", "quantity": "10", "unit_price": "500.00"}
INV = dict(invoice_number="I1", po_number="P1", vendor="Acme", invoice_date="2026-01-02",
           currency="INR", subtotal="5000", tax="900", total="5900", line_items=[LINE])
PO = dict(po_number="P1", vendor="Acme", order_date="2026-01-01", currency="INR",
          total="5000", line_items=[LINE])
TEXT = "I1 P1 Acme A 10 500.00 subtotal 5,000 tax 900 total 5,900"


class Fake:
    def __init__(self, *replies):
        self.replies = [json.dumps(r) for r in replies]

    def generate(self, system, text, schema):
        return self.replies.pop(0)


def doc(**meta):
    return ParsedDocument(filename="a.pdf", file_type="pdf", text=TEXT,
                          page_count=1, metadata=meta)


def test_end_to_end_match():
    assert process(doc(), doc(), Fake(INV, PO))["status"] == "matched"


def test_invented_value_goes_to_review():
    r = process(doc(), doc(), Fake({**INV, "tax": "901", "total": "5901"}, PO))
    assert r["status"] == "needs_review"
    assert r["review"]["invoice"]["unverified"] == ["tax", "total"]


def test_missing_value_stays_missing():
    r = process(doc(), doc(), Fake({**INV, "total": None}, PO))
    assert r["status"] == "needs_review"
    assert any(e.startswith("total") for e in r["review"]["invoice"]["errors"])


def test_scanned_page_skips_model():
    r = process(doc(pages_needing_ocr=[1]), doc(), Fake(PO))
    assert r["status"] == "needs_review"
