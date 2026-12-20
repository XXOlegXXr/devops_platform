import os

from sqlalchemy import URL, create_engine


def database_url():
    if "DATABASE_URL" in os.environ:
        return os.environ["DATABASE_URL"]
    return URL.create(
        "postgresql+psycopg", username=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"], host=os.environ["POSTGRES_HOST"],
        database=os.environ["POSTGRES_DB"],
    )


def database_engine():
    url = database_url()
    options = {}
    if str(url).startswith("postgresql"):
        options = dict(pool_timeout=2, connect_args={"connect_timeout": 2})
    return create_engine(url, pool_pre_ping=True, **options)
