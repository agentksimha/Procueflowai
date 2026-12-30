"""Synthetic benchmark.
  python -m evaluation.run              rules only, no model
  python -m evaluation.run --live 10    Gemini extraction + workflow on 10 cases
"""
import argparse
import json
import random
import time
from decimal import Decimal

from app.schemas.documents import Invoice, ParsedDocument, PurchaseOrder
from app.services.reconciliation import reconcile

FAULTS = [None, "price_variance", "quantity_over_po", "total_error", "currency_mismatch"]
EXTRA = {"price_variance": {"subtotal_over_po_total"},
         "quantity_over_po": {"subtotal_over_po_total"}}


def case(i, rng):
    fault = FAULTS[i % len(FAULTS)]
    qty, price = rng.randint(2, 50), rng.randint(10, 900)
    po = dict(po_number=f"PO-{i}", vendor="Acme Industrial", order_date="2026-01-01",
              currency="INR", total=str(qty * price),
              line_items=[dict(sku=f"SKU-{i}", quantity=str(qty), unit_price=str(price))])
    q = qty + (fault == "quantity_over_po")
    p = price + (fault == "price_variance")
    sub = q * p
    tax = sub * 18 // 100
    inv = dict(invoice_number=f"INV-{i}", po_number=f"PO-{i}", vendor="Acme Industrial",
               invoice_date="2026-02-01", subtotal=str(sub), tax=str(tax),
               currency="USD" if fault == "currency_mismatch" else "INR",
               total=str(sub + tax + (fault == "total_error")),
               line_items=[dict(sku=f"SKU-{i}", quantity=str(q), unit_price=str(p))])
    expected = {fault} | EXTRA.get(fault, set()) if fault else set()
    return inv, po, expected


def as_doc(kind, data):
    lines = [kind] + [f"{k}: {v}" for k, v in data.items() if k != "line_items"]
    lines += [", ".join(f"{k}: {v}" for k, v in item.items()) for item in data["line_items"]]
    return ParsedDocument(filename=f"{kind}.pdf", file_type="pdf",
                          text="\n".join(lines), page_count=1)


def field_accuracy(truth, record, model):
    want = model(**truth).model_dump(exclude_unset=True)
    got = record.model_dump() if record else {}
    pairs = [(want[k], got.get(k)) for k in want if k != "line_items"]
    for i, item in enumerate(want["line_items"]):
        found = got.get("line_items", [])
        pairs += [(v, found[i].get(k) if i < len(found) else None) for k, v in item.items()]
    return sum(a == b for a, b in pairs), len(pairs)


def evaluate(n=100, provider=None, seed=7):
    rng = random.Random(seed)
    tp = fp = fn = exact = false_alarm = clean = right = fields = failed = 0
    started = time.perf_counter()
    for i in range(n):
        inv, po, expected = case(i, rng)
        clean += not expected
        if provider:
            from app.agents.workflow import build_graph
            try:
                state = build_graph(provider).invoke(
                    {"invoice_doc": as_doc("invoice", inv), "po_doc": as_doc("po", po)})
            except Exception as exc:
                print(f"case {i} failed: {type(exc).__name__}")
                failed += 1
                clean -= not expected
                continue
            result = state["result"]
            for truth, key, model in ((inv, "invoice", Invoice), (po, "po", PurchaseOrder)):
                a, b = field_accuracy(truth, state[key]["record"], model)
                right, fields = right + a, fields + b
        else:
            result = reconcile(Invoice(**inv), PurchaseOrder(**po))
        got = {d["code"] for d in result.get("discrepancies", [])}
        tp, fp, fn = tp + len(got & expected), fp + len(got - expected), fn + len(expected - got)
        exact += got == expected and result["status"] != "needs_review"
        false_alarm += not expected and result["status"] != "matched"
    done = n - failed
    div = lambda a, b: round(a / b, 3) if b else None
    report = {"cases": n, "failed": failed, "precision": div(tp, tp + fp),
              "recall": div(tp, tp + fn), "f1": div(2 * tp, 2 * tp + fp + fn),
              "exact_match": div(exact, done), "false_escalation_rate": div(false_alarm, clean),
              "seconds_per_case": div(time.perf_counter() - started, done)}
    if provider:
        report["field_accuracy"] = div(right, fields)
    return report


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--live", type=int, default=0)
    live = args.parse_args().live
    llm = None
    if live:
        from app.services.llm import GeminiProvider
        llm = GeminiProvider()
    print(json.dumps(evaluate(live or 100, llm), indent=2))
