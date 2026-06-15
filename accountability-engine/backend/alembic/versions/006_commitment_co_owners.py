"""Add commitment_co_owners table for shared task ownership."""

from alembic import op
import sqlalchemy as sa

revision = "006_commitment_co_owners"
down_revision = "005_meeting_channel_sends"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "commitment_co_owners",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("commitment_id", sa.UUID(), nullable=False),
        sa.Column("person_id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(["commitment_id"], ["commitments.id"]),
        sa.ForeignKeyConstraint(["person_id"], ["people.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("commitment_id", "person_id", name="uq_co_owner"),
    )
    op.create_index("ix_commitment_co_owners_commitment_id", "commitment_co_owners", ["commitment_id"])


def downgrade() -> None:
    op.drop_index("ix_commitment_co_owners_commitment_id", table_name="commitment_co_owners")
    op.drop_table("commitment_co_owners")
