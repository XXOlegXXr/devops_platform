"""Version the catalog and persist delivery and processing state."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"


def upgrade():
    catalog = op.create_table(
        "catalog",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("revision", sa.Integer, nullable=False),
    )
    op.bulk_insert(catalog, [{"id": 1, "revision": 0}])
    for name in ("outbox", "processed_events"):
        columns = [
            sa.Column("event_id", sa.String(36), primary_key=True),
            sa.Column("item_id", sa.Integer, nullable=False),
        ]
        if name == "outbox":
            columns.append(sa.Column("trace_headers", sa.JSON, nullable=False))
        op.create_table(name, *columns)


def downgrade():
    for name in ("processed_events", "outbox", "catalog"):
        op.drop_table(name)
