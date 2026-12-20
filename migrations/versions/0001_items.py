"""Create the item catalog."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None


def upgrade():
    op.create_table(
        "items",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("price", sa.Numeric(10, 2), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("length(trim(name)) BETWEEN 1 AND 100", name="items_name_length"),
        sa.CheckConstraint("price >= 0", name="items_price_nonnegative"),
    )


def downgrade():
    op.drop_table("items")
