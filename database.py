from sqlalchemy import create_engine, text

DB_USER = "postgres"
DB_PASSWORD = "scarlet1"
DB_HOST = "localhost"
DB_PORT = "5432"
DB_NAME = "Sports_League"

engine = create_engine(f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}")

def execute_query(query, params=None, fetch=False, returning=False):
    with engine.begin() as connection:  # ✅ commits automatically on success
        result = connection.execute(text(query), params or {})
        if returning:
            return result.fetchone()[0]
        if fetch:
            return result.fetchall()





