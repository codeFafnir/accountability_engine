"""Add status_updates table for commitment status history."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "004_status_updates"
down_revision = "003_discord_summary_sent_at"
branch_labels = None
depends_on = None

commitment_status_enum = postgresql.ENUM(
    "pending_identity",
    "open",
    "on_track",
    "approaching",
    "due_today",
    "overdue",
    "completed",
    "renegotiated",
    "disputed",
    "withdrawn",
    name="commitmentstatus",
    create_type=False,
)


def upgrade() -> None:
    op.create_table(
        "status_updates",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("commitment_id", sa.UUID(), nullable=False),
        sa.Column("previous_status", commitment_status_enum, nullable=False),
        sa.Column("new_status", commitment_status_enum, nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["commitment_id"], ["commitments.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_status_updates_commitment_id", "status_updates", ["commitment_id"])


def downgrade() -> None:
    op.drop_index("ix_status_updates_commitment_id", table_name="status_updates")
    op.drop_table("status_updates")
