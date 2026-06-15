"""Add meeting_channel_sends table for per-(meeting, channel, owner) dedup."""

from alembic import op
import sqlalchemy as sa

revision = "005_meeting_channel_sends"
down_revision = "004_status_updates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "meeting_channel_sends",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("meeting_id", sa.UUID(), nullable=False),
        sa.Column("channel_id", sa.String(64), nullable=False),
        sa.Column("owner_id", sa.UUID(), nullable=True),
        sa.Column("discord_message_id", sa.String(64), nullable=True),
        sa.Column("discord_thread_id", sa.String(64), nullable=True),
        sa.Column("mock", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "sent_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["meeting_id"], ["meetings.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["owner_id"], ["people.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "meeting_id", "channel_id", "owner_id", name="uq_meeting_channel_owner"
        ),
    )
    op.create_index(
        "ix_meeting_channel_sends_meeting_id",
        "meeting_channel_sends",
        ["meeting_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_meeting_channel_sends_meeting_id", table_name="meeting_channel_sends"
    )
    op.drop_table("meeting_channel_sends")
