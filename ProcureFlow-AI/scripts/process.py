"""Usage: python -m scripts.process <invoice file> <po file>"""
import json
import sys

from app.config import Settings
from app.ingestion.parsers import parse_document
from app.services.llm import GeminiProvider
from app.services.pipeline import process

if __name__ == "__main__":
    settings = Settings()
    docs = [parse_document(p, settings.max_file_bytes) for p in sys.argv[1:3]]
    print(json.dumps(process(*docs, GeminiProvider(settings)), indent=2))
