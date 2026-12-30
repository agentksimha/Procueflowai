"""Provider adapter: business code only sees `generate(system, text, schema) -> str`."""
import time

from google import genai
from google.genai import errors, types

from app.config import Settings


class GeminiProvider:
    def __init__(self, settings: Settings | None = None, attempts: int = 3):
        s = settings or Settings()
        if not s.gemini_api_key or s.gemini_api_key == "your_api_key_here":
            raise RuntimeError("Set GEMINI_API_KEY in .env")
        self.client = genai.Client(api_key=s.gemini_api_key,
                                   http_options=types.HttpOptions(timeout=60_000))
        self.model, self.attempts = s.gemini_model, attempts

    def generate(self, system: str, text: str, schema: type) -> str:
        config = types.GenerateContentConfig(
            system_instruction=system, temperature=0,
            response_mime_type="application/json", response_schema=schema)
        for attempt in range(1, self.attempts + 1):
            try:
                return self.client.models.generate_content(
                    model=self.model, contents=text, config=config).text or ""
            except errors.APIError as exc:
                if exc.code not in (429, 500, 502, 503, 504) or attempt == self.attempts:
                    raise
                time.sleep(2 ** attempt)
