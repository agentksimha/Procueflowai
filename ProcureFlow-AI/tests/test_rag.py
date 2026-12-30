import json

import numpy as np
from fastapi.testclient import TestClient

from app.api.main import create_app
from app.config import Settings
from app.rag.pipeline import INSUFFICIENT
from tests.test_api import UP, files
from tests.test_extraction import Fake


class Models:
    def embed(self, texts):
        return np.array([[1.0, t.count("Acme")] for t in texts])

    def rerank(self, q, texts):
        return [len(t) for t in texts]


def test_index_and_ask(tmp_path):
    good = {"sufficient": True, "answer": "Acme.", "citations": [1]}
    settings = Settings(_env_file=None, api_keys="u:uploader",
                        database_url=f"sqlite:///{tmp_path}/t.db")
    llm = Fake(good, {**good, "citations": [9]})
    c = TestClient(create_app(settings, llm, Models()))
    ask = lambda: c.post("/ask", json={"question": "Who?"}, headers=UP).json()
    assert ask()["answer"] == INSUFFICIENT
    f = {"file": files()["po"]}
    assert c.post("/policies", files=f, headers=UP).json()["added"] == 1
    assert c.post("/policies", files=f, headers=UP).json()["added"] == 0
    assert ask()["sources"][0]["filename"] == "po.docx"
    assert ask()["answer"] == INSUFFICIENT  # citation that does not exist
