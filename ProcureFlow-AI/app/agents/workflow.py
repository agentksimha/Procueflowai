from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from app.services.extraction import extract
from app.services.reconciliation import reconcile


class State(TypedDict, total=False):
    invoice_doc: Any
    po_doc: Any
    invoice: dict
    po: dict
    review: dict
    result: dict
    trace: list[str]


def build_graph(provider, lookup=None):
    def step(state, name, **update):
        return {**update, "trace": state.get("trace", []) + [name]}

    def extract_docs(state):
        out, review = {}, {}
        for name, kind in (("invoice", "invoice"), ("po", "po")):
            doc = state[f"{name}_doc"]
            r = out[name] = extract(doc, kind, provider)
            ocr = doc.metadata.get("ocr_confidence", {})
            if r["errors"] or r["unverified"] or ocr:
                review[name] = {"errors": r["errors"], "unverified": r["unverified"],
                                "ocr_confidence": ocr}
        return step(state, "extract", review=review, **out)

    def route(state):
        ok = state["invoice"]["record"] and state["po"]["record"]
        return "reconcile" if ok else "escalate"

    def check(state):
        result = reconcile(state["invoice"]["record"], state["po"]["record"])
        if state["review"]:
            result.update(status="needs_review", recommendation="request_correction_or_review")
        return step(state, "reconcile", result=result)

    def escalate(state):
        return step(state, "escalate", result={"status": "needs_review"})

    def policy(state):
        codes = [d["code"].replace("_", " ") for d in state["result"]["discrepancies"]]
        try:
            evidence = lookup("procurement policy on " + ", ".join(sorted(set(codes))))
        except Exception as exc:
            evidence = []
            state["result"]["policy_error"] = type(exc).__name__
        return step(state, "policy_lookup",
                    result={**state["result"], "policy_evidence": evidence})

    def needs_policy(state):
        return "policy" if lookup and state["result"]["discrepancies"] else END

    g = StateGraph(State)
    for name, fn in (("extract", extract_docs), ("reconcile", check),
                     ("escalate", escalate), ("policy", policy)):
        g.add_node(name, fn)
    g.add_edge(START, "extract")
    g.add_conditional_edges("extract", route, ["reconcile", "escalate"])
    g.add_conditional_edges("reconcile", needs_policy, ["policy", END])
    g.add_edge("escalate", END)
    g.add_edge("policy", END)
    return g.compile()
