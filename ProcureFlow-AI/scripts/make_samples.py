import json
from pathlib import Path

import pymupdf
from docx import Document
from openpyxl import Workbook

out = Path("data/raw")
out.mkdir(parents=True, exist_ok=True)
po = {"po_number": "PO-1001", "vendor": "Acme Industrial", "order_date": "2026-11-02",
      "currency": "INR", "total": "5000.00",
      "line_items": [{"sku": "BRG-01", "quantity": "10", "unit_price": "500.00"}]}
inv = {"invoice_number": "INV-77", "po_number": "PO-1001", "vendor": "Acme Industrial",
       "invoice_date": "2026-11-20", "currency": "INR", "subtotal": "5200.00",
       "tax": "936.00", "total": "6136.00",
       "line_items": [{"sku": "BRG-01", "quantity": "10", "unit_price": "520.00"}]}
(out / "po.json").write_text(json.dumps(po, indent=2))
(out / "invoice.json").write_text(json.dumps(inv, indent=2))

pdf = pymupdf.open()
pdf.new_page().insert_text((72, 72), "INVOICE INV-77\nDate 2026-11-20\nPO-1001\nAcme Industrial\nBRG-01 10 x 520.00 INR\nSubtotal 5200.00\nTax 936.00\nTotal 6136.00")
pdf.save(out / "invoice.pdf")

doc = Document()
doc.add_paragraph("PURCHASE ORDER PO-1001 - Acme Industrial")
doc.add_paragraph("Order date 2026-11-02")
doc.add_paragraph("BRG-01, qty 10, unit price INR 500.00")
doc.add_paragraph("Total (excl. tax) INR 5000.00")
doc.save(out / "po.docx")

book = Workbook()
book.active.title = "Quotation"
for row in (["vendor", "sku", "qty", "unit_price", "lead_days"], ["Bharat Supplies", "BRG-01", 10, 510, 7]):
    book.active.append(row)
book.save(out / "quotation.xlsx")
print("Samples written to data/raw")
