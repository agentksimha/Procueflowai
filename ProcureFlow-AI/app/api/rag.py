from fastapi import Depends, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import PolicyChunk
from app.rag.pipeline import INSUFFICIENT, LocalModels, answer, build_index, chunk, retrieve


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)


def register(app, engine, user, read, get_provider, models=None):
    state = {"models": models, "cache": None}

    def get_models():
        state["models"] = state["models"] or LocalModels()
        return state["models"]

    @app.post("/policies")
    def add_policy(file: UploadFile, actor: str = Depends(user)):
        doc, checksum = read(file)
        if doc.metadata.get("pages_needing_ocr"):
            raise HTTPException(422, "Document has pages that need OCR")
        with Session(engine) as db:
            if db.scalar(select(PolicyChunk).where(PolicyChunk.checksum == checksum).limit(1)):
                return {"added": 0}
            rows = [PolicyChunk(checksum=checksum, filename=(file.filename or "")[-255:],
                                page=page, text=text) for page, text in chunk(doc)]
            db.add_all(rows)
            db.commit()
            return {"added": len(rows)}

    def search(question):
        with Session(engine) as db:
            chunks = [{"id": r.id, "filename": r.filename, "page": r.page, "text": r.text}
                      for r in db.scalars(select(PolicyChunk).order_by(PolicyChunk.id))]
        if not chunks:
            return []
        key = tuple(c["id"] for c in chunks)
        cache = state["cache"]
        if not cache or cache[0] != key:
            cache = state["cache"] = (key, build_index(chunks, get_models()))
        return retrieve(question, chunks, cache[1], get_models())

    @app.post("/ask")
    def ask(body: Question, actor: str = Depends(user)):
        passages = search(body.question)
        if not passages:
            return {"answer": INSUFFICIENT, "sources": []}
        try:
            return answer(body.question, passages, get_provider())
        except Exception as exc:
            raise HTTPException(502, f"Generation failed: {type(exc).__name__}") from exc

    return search
