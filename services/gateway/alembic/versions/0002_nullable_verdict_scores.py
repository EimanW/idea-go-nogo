"""Allow verdicts from failed gates to be saved without invented scores."""

from alembic import op
import sqlalchemy as sa

revision = "0002_nullable_verdict_scores"
down_revision = "0001_gateway_data"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "verdicts",
        "score",
        existing_type=sa.Float(),
        nullable=True,
    )
    op.alter_column(
        "verdicts",
        "confidence",
        existing_type=sa.Float(),
        nullable=True,
    )


def downgrade() -> None:
    op.alter_column(
        "verdicts",
        "confidence",
        existing_type=sa.Float(),
        nullable=False,
    )
    op.alter_column(
        "verdicts",
        "score",
        existing_type=sa.Float(),
        nullable=False,
    )
