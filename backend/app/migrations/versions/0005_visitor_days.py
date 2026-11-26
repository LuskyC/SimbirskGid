"""Суточные итоги посещений и расчётов."""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("visitor_days", sa.Column("day", sa.Date(), primary_key=True),
                    sa.Column("visits", sa.Integer(), nullable=False),
                    sa.Column("calculations", sa.Integer(), nullable=False))


def downgrade() -> None:
    op.drop_table("visitor_days")
