import os

from alembic import context
from sqlalchemy import create_engine

from app.models import Base


with create_engine(os.environ["DATABASE_URL"]).connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        # Serialize concurrent init containers before Alembic reads its revision.
        if connection.dialect.name == "postgresql":
            connection.exec_driver_sql("SELECT pg_advisory_xact_lock(1729001)")
        context.run_migrations()
