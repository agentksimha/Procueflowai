from sqlalchemy import create_engine, text

from app.config import Settings

if __name__ == "__main__":
    with create_engine(Settings().database_url).connect() as conn:
        conn.execute(text("SELECT 1"))
    print("PostgreSQL connection OK")
