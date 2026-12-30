from app.agents.workflow import build_graph


def process(invoice_doc, po_doc, provider, lookup=None) -> dict:
    state = build_graph(provider, lookup).invoke({"invoice_doc": invoice_doc, "po_doc": po_doc})
    return {**state["result"], "review": state["review"], "trace": state["trace"]}
