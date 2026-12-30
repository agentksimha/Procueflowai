# ProcureFlow AI

Procurement document intelligence: reads invoices and purchase orders, reconciles them with
deterministic rules, answers policy questions with citations, and records human approval.

## Architecture
```mermaid
flowchart LR
    U[User] --> S[Streamlit UI] --> A[FastAPI]
    A --> P[Parsers and OCR]
    A --> W[LangGraph workflow]
    A --> R[RAG pipeline]
    W --> G[Gemini]
    R --> G
    R --> F[(FAISS index)]
    A --> D[(SQL database)]
```

## Document ingestion
```mermaid
flowchart TD
    A[PDF, DOCX or XLSX] --> B{Format, size and content valid?}
    B -- No --> X[Reject with an error]
    B -- Yes --> C[Extract text]
    C --> D{PDF page without text?}
    D -- Yes --> E[Tesseract OCR with confidence score]
    D -- No --> F[Parsed document]
    E --> F
```

## Reconciliation workflow (LangGraph)
```mermaid
flowchart TD
    A[Invoice and PO] --> B[Gemini structured extraction]
    B --> C[Schema validation and source-text check]
    C --> D{Both records valid?}
    D -- No --> E[Escalate for review]
    D -- Yes --> F[Deterministic reconciliation]
    F --> G{Discrepancies and policies indexed?}
    G -- Yes --> H[Attach policy passages]
    G -- No --> I[Result]
    H --> I
```
Checks: PO number, vendor, currency, items, unit price, quantity, line totals, subtotal and total.
A result with unverified values or OCR text is marked `needs_review`.

## Human approval
```mermaid
flowchart LR
    A[Uploader creates run] --> B[Pending]
    B --> C{Reviewer, a different user}
    C --> D[Approved]
    C --> E[Rejected]
    C --> F[Correction requested]
```
Approving an exception requires a comment. Run creation and decisions are written to an audit log.

## Policy question answering (RAG)
```mermaid
flowchart TD
    A[Policy document] --> B[Chunk by page] --> C[MiniLM embeddings] --> D[(FAISS)]
    Q[Question] --> D
    D --> E[Cross-encoder reranking] --> F[Gemini answer]
    F --> G{Sufficient and citations valid?}
    G -- Yes --> H[Answer with sources]
    G -- No --> I[Insufficient evidence]
```

## Setup (Windows PowerShell)
Requires Python 3.11, Docker Desktop, Tesseract (on PATH) and a Gemini API key.

    py -3.11 -m venv .venv; .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    copy .env.example .env      # set GEMINI_API_KEY and two different API_KEYS
    docker compose up -d
    python -m app.database.check
    uvicorn app.api.main:create_app --factory
    streamlit run frontend/app.py   # second terminal

API docs: http://127.0.0.1:8000/docs

## Tests and evaluation
    pytest
    python -m evaluation.run             # reconciliation rules on 100 synthetic cases
    python -m evaluation.run --live 10   # Gemini extraction and workflow on 10 synthetic cases

## Sample data
    python -m scripts.make_samples
    python -m scripts.process data/raw/invoice.pdf data/raw/po.docx

## Conventions
PO totals are pre-tax and price tolerance is 0%.
