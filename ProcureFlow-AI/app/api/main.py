import hashlib
import tempfile
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import rag
from app.config import Settings
from app.database.models import ApprovalRequest, AuditLog, Base, WorkflowRun, now
from app.ingestion.parsers import IngestionError, parse_document
from app.services.llm import GeminiProvider
from app.services.pipeline import process


class Decision(BaseModel):
    action: Literal["approved", "rejected", "correction_requested"]
    comment: str = Field(default="", max_length=1000)


def create_app(settings: Settings | None = None, provider=None, models=None) -> FastAPI:
    settings = settings or Settings()
    engine = create_engine(settings.database_url)
    Base.metadata.create_all(engine)
    app = FastAPI(title="ProcureFlow AI")
    keys = dict(pair.split(":", 1) for pair in settings.api_keys.split(",") if ":" in pair)

    def user(x_api_key: str = Header(default="")) -> str:
        if x_api_key not in keys:
            raise HTTPException(401, "Invalid API key")
        return keys[x_api_key]

    def view(db, run):
        approval = db.scalar(select(ApprovalRequest).where(ApprovalRequest.run_id == run.id))
        events = db.scalars(select(AuditLog).where(AuditLog.run_id == run.id)
                            .order_by(AuditLog.id))
        return {"id": run.id, "status": run.status, "result": run.result,
                "approval": {"state": approval.state, "reviewer": approval.reviewer,
                             "comment": approval.comment},
                "audit": [{"actor": e.actor, "event": e.event, "at": e.at.isoformat()}
                          for e in events]}

    def read(upload: UploadFile):
        data = upload.file.read(settings.max_file_bytes + 1)
        if len(data) > settings.max_file_bytes:
            raise HTTPException(413, "File exceeds the size limit")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ("upload" + Path(upload.filename or "").suffix.lower())
            path.write_bytes(data)
            try:
                doc = parse_document(path, settings.max_file_bytes)
            except IngestionError as exc:
                raise HTTPException(422, str(exc)) from exc
        return doc, hashlib.sha256(data).hexdigest()

    search = rag.register(app, engine, user, read,
                 lambda: provider or GeminiProvider(settings), models)

    @app.get("/runs")
    def list_runs(actor: str = Depends(user)):
        with Session(engine) as db:
            rows = db.execute(select(WorkflowRun.id, WorkflowRun.status, ApprovalRequest.state)
                              .join(ApprovalRequest, ApprovalRequest.run_id == WorkflowRun.id)
                              .order_by(WorkflowRun.id.desc()).limit(50))
            return [{"id": i, "status": s, "approval": a} for i, s, a in rows]

    @app.post("/runs")
    def create_run(invoice: UploadFile, po: UploadFile, actor: str = Depends(user)):
        (inv_doc, a), (po_doc, b) = read(invoice), read(po)
        key = f"{a}:{b}"
        with Session(engine) as db:
            query = select(WorkflowRun).where(WorkflowRun.idempotency_key == key)
            if existing := db.scalar(query):
                return view(db, existing)
            try:
                result = process(inv_doc, po_doc, provider or GeminiProvider(settings), search)
            except Exception as exc:
                raise HTTPException(502, f"Extraction failed: {type(exc).__name__}") from exc
            run = WorkflowRun(idempotency_key=key, status=result["status"],
                              result=result, created_by=actor)
            try:
                db.add(run)
                db.flush()
                db.add_all([ApprovalRequest(run_id=run.id),
                            AuditLog(run_id=run.id, actor=actor, event="run_created")])
                db.commit()
            except IntegrityError:
                db.rollback()
                run = db.scalar(query)
            return view(db, run)

    @app.get("/runs/{run_id}")
    def get_run(run_id: int, actor: str = Depends(user)):
        with Session(engine) as db:
            if not (run := db.get(WorkflowRun, run_id)):
                raise HTTPException(404, "Run not found")
            return view(db, run)

    @app.post("/runs/{run_id}/decision")
    def decide(run_id: int, body: Decision, actor: str = Depends(user)):
        with Session(engine) as db:
            if not (run := db.get(WorkflowRun, run_id)):
                raise HTTPException(404, "Run not found")
            if run.created_by == actor:
                raise HTTPException(403, "You cannot review your own run")
            if body.action == "approved" and run.status != "matched" and not body.comment.strip():
                raise HTTPException(422, "A comment is required to approve an exception")
            changed = db.execute(
                update(ApprovalRequest)
                .where(ApprovalRequest.run_id == run_id, ApprovalRequest.state == "pending")
                .values(state=body.action, reviewer=actor, comment=body.comment, decided_at=now())
            ).rowcount
            if not changed:
                raise HTTPException(409, "This run was already decided")
            db.add(AuditLog(run_id=run_id, actor=actor, event=body.action))
            db.commit()
            return view(db, run)

    return app
