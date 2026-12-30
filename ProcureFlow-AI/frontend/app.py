import os

import httpx
import streamlit as st

API = os.getenv("API_URL", "http://127.0.0.1:8000")
st.set_page_config(page_title="ProcureFlow AI", layout="wide")
st.title("ProcureFlow AI")
key = st.sidebar.text_input("API key", type="password")
if not key:
    st.info("Enter your API key in the sidebar.")
    st.stop()


def call(method, path, **kw):
    try:
        r = httpx.request(method, API + path, headers={"X-API-Key": key}, timeout=300, **kw)
    except httpx.HTTPError:
        st.error("Could not reach the API, or it timed out.")
        return None
    if r.is_error:
        st.error(f"{r.status_code}: {r.text[:300]}")
        return None
    return r.json()


def part(f):
    return (f.name, f.getvalue())


new, review, policy = st.tabs(["New run", "Review", "Policies"])

with new:
    inv = st.file_uploader("Invoice", type=["pdf", "docx", "xlsx"])
    po = st.file_uploader("Purchase order", type=["pdf", "docx", "xlsx"])
    if st.button("Reconcile", disabled=not (inv and po)):
        if run := call("POST", "/runs", files={"invoice": part(inv), "po": part(po)}):
            st.success(f"Run {run['id']}: {run['status']}")
            st.json(run["result"])

with review:
    runs = call("GET", "/runs") or []
    if not runs:
        st.write("No runs yet.")
    else:
        chosen = st.selectbox("Run", runs, format_func=lambda r:
                              f"#{r['id']} | {r['status']} | {r['approval']}")
        if run := call("GET", f"/runs/{chosen['id']}"):
            st.dataframe(run["result"].get("discrepancies", []))
            st.json(run, expanded=False)
            comment = st.text_area("Comment", key=f"c{run['id']}")
            options = {"Approve": "approved", "Reject": "rejected",
                       "Request correction": "correction_requested"}
            for col, (label, action) in zip(st.columns(3), options.items()):
                if col.button(label, disabled=run["approval"]["state"] != "pending"):
                    if call("POST", f"/runs/{run['id']}/decision",
                            json={"action": action, "comment": comment}):
                        st.rerun()

with policy:
    doc = st.file_uploader("Policy or contract", type=["pdf", "docx", "xlsx"])
    if st.button("Index", disabled=not doc):
        if out := call("POST", "/policies", files={"file": part(doc)}):
            st.success(f"Added {out['added']} chunks (0 means already indexed)")
    q = st.text_input("Question")
    if st.button("Ask", disabled=len(q) < 3):
        if out := call("POST", "/ask", json={"question": q}):
            st.text(out["answer"])
            for s in out["sources"]:
                with st.expander(f"[{s['n']}] {s['filename']}, page {s['page'] or 'n/a'}"):
                    st.text(s["text"])
