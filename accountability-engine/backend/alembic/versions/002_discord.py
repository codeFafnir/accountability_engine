"""Migrate Slack fields to Discord."""

import sqlalchemy as sa
from alembic import op

revision = "002_discord"
down_revision = "001"
branch_labels = None
depends_on = None


def _column_exists(table: str, column: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return any(col["name"] == column for col in inspector.get_columns(table))


def _table_exists(table: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return table in inspector.get_table_names()


def upgrade() -> None:
    # Fresh installs use 001 with Discord columns already; only upgrade legacy Slack DBs.
    if _column_exists("people", "slack_user_id"):
        op.alter_column("people", "slack_user_id", new_column_name="discord_user_id")

    if _column_exists("follow_ups", "slack_channel"):
        op.alter_column("follow_ups", "slack_channel", new_column_name="discord_channel_id")

    if _column_exists("follow_ups", "slack_thread_ts"):
        op.alter_column("follow_ups", "slack_thread_ts", new_column_name="discord_thread_id")

    if _table_exists("slack_messages"):
        op.rename_table("slack_messages", "discord_messages")

    if _table_exists("discord_messages") and _column_exists("discord_messages", "slack_ts"):
        op.alter_column("discord_messages", "slack_ts", new_column_name="discord_message_id")


def downgrade() -> None:
    if _column_exists("discord_messages", "discord_message_id"):
        op.alter_column("discord_messages", "discord_message_id", new_column_name="slack_ts")

    if _table_exists("discord_messages") and not _table_exists("slack_messages"):
        op.rename_table("discord_messages", "slack_messages")

    if _column_exists("follow_ups", "discord_thread_id"):
        op.alter_column("follow_ups", "discord_thread_id", new_column_name="slack_thread_ts")

    if _column_exists("follow_ups", "discord_channel_id"):
        op.alter_column("follow_ups", "discord_channel_id", new_column_name="slack_channel")

    if _column_exists("people", "discord_user_id"):
        op.alter_column("people", "discord_user_id", new_column_name="slack_user_id")
