"""Deterministic invoice-to-PO matching. No LLM, no floats, never auto-approves."""
from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from app.schemas.documents import Invoice, PurchaseOrder

CENT = Decimal("0.01")


def money(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def _norm(s: str) -> str:
    return " ".join(s.split()).casefold()


def reconcile(invoice: Invoice, po: PurchaseOrder,
              price_tolerance_pct: Decimal = Decimal("0")) -> dict:
    issues = []

    def flag(code, expected, actual, sku=None):
        issues.append({"code": code, "sku": sku, "expected": str(expected), "actual": str(actual)})

    for field in ("po_number", "vendor", "currency"):
        a, b = getattr(po, field), getattr(invoice, field)
        if _norm(a) != _norm(b):
            flag(f"{field}_mismatch", a, b)

    ordered = defaultdict(list)
    for item in po.line_items:
        ordered[_norm(item.sku)].append(item)
    billed = defaultdict(Decimal)

    for item in invoice.line_items:
        key = _norm(item.sku)
        billed[key] += item.quantity
        computed = money(item.quantity * item.unit_price)
        if item.line_total is not None and money(item.line_total) != computed:
            flag("line_total_error", computed, item.line_total, item.sku)
        if key not in ordered:
            flag("item_not_on_po", "none", item.quantity, item.sku)
            continue
        prices = {x.unit_price for x in ordered[key]}
        if len(prices) > 1:
            flag("ambiguous_po_price", sorted(map(str, prices)), item.unit_price, item.sku)
            continue
        price = prices.pop()
        if abs(item.unit_price - price) > price * price_tolerance_pct / 100:
            flag("price_variance", price, item.unit_price, item.sku)

    for key, qty in billed.items():
        if key in ordered:
            limit = sum(x.quantity for x in ordered[key])
            if qty > limit:
                flag("quantity_over_po", limit, qty, ordered[key][0].sku)

    lines = money(sum(money(i.quantity * i.unit_price) for i in invoice.line_items))
    if money(invoice.subtotal) != lines:
        flag("subtotal_error", lines, invoice.subtotal)
    total = money(invoice.subtotal + invoice.tax)
    if money(invoice.total) != total:
        flag("total_error", total, invoice.total)
    cap = money(po.total * (1 + price_tolerance_pct / 100))
    if invoice.subtotal > cap:
        flag("subtotal_over_po_total", cap, invoice.subtotal)

    return {
        "status": "discrepancies" if issues else "matched",
        "discrepancies": issues,
        "recommendation": "request_correction_or_review" if issues else "send_for_human_approval",
        "not_checked": ["tax rate", "earlier invoices against the same PO", "duplicate invoices"],
    }
