from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "postgresql+psycopg://procureflow:procureflow_dev@localhost:5432/procureflow"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    app_env: str = "development"
    max_file_bytes: int = 20 * 1024 * 1024
    api_keys: str = ""  # "key:name,key2:name2"
