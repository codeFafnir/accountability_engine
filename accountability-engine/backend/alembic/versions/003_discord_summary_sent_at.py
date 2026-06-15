"""Add discord_summary_sent_at to meetings for send dedup."""

from alembic import op
import sqlalchemy as sa

revision = "003_discord_summary_sent_at"
down_revision = "002_transcript_aliases"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "meetings",
        sa.Column("discord_summary_sent_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("meetings", "discord_summary_sent_at")
