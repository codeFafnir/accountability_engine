"""initial schema

Revision ID: 001
Revises:
Create Date: 2026-05-24
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "people",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("display_name", sa.String(256), nullable=False),
        sa.Column("email", sa.String(256), nullable=True),
        sa.Column("discord_user_id", sa.String(64), nullable=True, unique=True),
        sa.Column("google_refresh_token", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_people_email", "people", ["email"])

    op.create_table(
        "calendar_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("external_id", sa.String(256), nullable=False, unique=True),
        sa.Column("person_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("people.id"), nullable=True),
        sa.Column("title", sa.String(512), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attendee_emails", postgresql.JSONB(), nullable=True),
        sa.Column("is_all_day", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("synced_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "meetings",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("title", sa.String(512), server_default="Untitled meeting"),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_type", sa.String(64), server_default="zoom_vtt"),
        sa.Column("calendar_event_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("calendar_events.id"), nullable=True),
        sa.Column("raw_vtt_path", sa.String(1024), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "speaker_aliases",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("transcript_label", sa.String(256), nullable=False),
        sa.Column("person_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("people.id"), nullable=True),
        sa.Column(
            "resolution_status",
            sa.Enum(
                "auto",
                "confirmed",
                "ambiguous",
                "unresolved",
                "blocked",
                name="resolutionstatus",
            ),
            server_default="unresolved",
        ),
        sa.Column("resolution_source", sa.String(128), nullable=True),
        sa.Column("match_confidence", sa.Float(), server_default="0"),
        sa.Column("evidence", postgresql.JSONB(), nullable=True),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("meeting_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("meetings.id"), nullable=True),
    )
    op.create_index("ix_speaker_aliases_transcript_label", "speaker_aliases", ["transcript_label"])

    op.create_table(
        "transcript_segments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("meeting_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("meetings.id"), nullable=False),
        sa.Column("speaker_label", sa.String(256), nullable=False),
        sa.Column("speaker_alias_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("speaker_aliases.id"), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("start_ms", sa.Integer(), server_default="0"),
        sa.Column("end_ms", sa.Integer(), server_default="0"),
        sa.Column("segment_index", sa.Integer(), nullable=False),
    )
    op.create_index("ix_transcript_segments_meeting_id", "transcript_segments", ["meeting_id"])

    op.create_table(
        "commitments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("meeting_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("meetings.id"), nullable=False),
        sa.Column("owner_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("people.id"), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "status",
            sa.Enum(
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
            ),
            server_default="open",
        ),
        sa.Column("escalation_level", sa.Integer(), server_default="0"),
        sa.Column("disputed", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("informal_filtered", sa.Boolean(), server_default=sa.text("false")),
        sa.Column("extraction_confidence", sa.Float(), nullable=True),
        sa.Column("gemini_request_id", sa.String(128), nullable=True),
        sa.Column("gemini_model", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_commitments_meeting_id", "commitments", ["meeting_id"])

    op.create_table(
        "commitment_dependencies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("commitment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("commitments.id"), nullable=False),
        sa.Column("blocked_person_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("people.id"), nullable=False),
    )
    op.create_index("ix_commitment_dependencies_commitment_id", "commitment_dependencies", ["commitment_id"])

    op.create_table(
        "transcript_citations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("commitment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("commitments.id"), nullable=False),
        sa.Column("segment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("transcript_segments.id"), nullable=True),
        sa.Column("excerpt", sa.Text(), nullable=False),
        sa.Column("speaker_label", sa.String(256), nullable=False),
    )
    op.create_index("ix_transcript_citations_commitment_id", "transcript_citations", ["commitment_id"])

    op.create_table(
        "follow_ups",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("commitment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("commitments.id"), nullable=False),
        sa.Column("tone_level", sa.Integer(), nullable=False),
        sa.Column("draft_message", sa.Text(), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "state",
            sa.Enum("scheduled", "sent", "cancelled", name="followupstate"),
            server_default="scheduled",
        ),
        sa.Column("discord_channel_id", sa.String(64), nullable=True),
        sa.Column("discord_thread_id", sa.String(64), nullable=True),
    )
    op.create_index("ix_follow_ups_commitment_id", "follow_ups", ["commitment_id"])

    op.create_table(
        "discord_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("follow_up_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("follow_ups.id"), nullable=True),
        sa.Column("discord_message_id", sa.String(64), nullable=False),
        sa.Column("channel_id", sa.String(64), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "renegotiation_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("commitment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("commitments.id"), nullable=False),
        sa.Column("user_reply", sa.Text(), nullable=False),
        sa.Column("llm_patch", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_renegotiation_events_commitment_id", "renegotiation_events", ["commitment_id"])

    op.create_table(
        "audit_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("entity_type", sa.String(64), nullable=False),
        sa.Column("entity_id", sa.String(64), nullable=False),
        sa.Column("event_type", sa.String(128), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "rag_index_state",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("corpus", sa.String(64), nullable=False, unique=True),
        sa.Column("index_path", sa.String(1024), nullable=False),
        sa.Column("chunk_count", sa.Integer(), server_default="0"),
        sa.Column("last_built_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("backend", sa.String(32), server_default="hnsw"),
    )


def downgrade() -> None:
    op.drop_table("rag_index_state")
    op.drop_table("audit_events")
    op.drop_index("ix_renegotiation_events_commitment_id", table_name="renegotiation_events")
    op.drop_table("renegotiation_events")
    op.drop_table("discord_messages")
    op.drop_index("ix_follow_ups_commitment_id", table_name="follow_ups")
    op.drop_table("follow_ups")
    op.drop_index("ix_transcript_citations_commitment_id", table_name="transcript_citations")
    op.drop_table("transcript_citations")
    op.drop_index("ix_commitment_dependencies_commitment_id", table_name="commitment_dependencies")
    op.drop_table("commitment_dependencies")
    op.drop_index("ix_commitments_meeting_id", table_name="commitments")
    op.drop_table("commitments")
    op.drop_index("ix_transcript_segments_meeting_id", table_name="transcript_segments")
    op.drop_table("transcript_segments")
    op.drop_index("ix_speaker_aliases_transcript_label", table_name="speaker_aliases")
    op.drop_table("speaker_aliases")
    op.drop_table("meetings")
    op.drop_table("calendar_events")
    op.drop_index("ix_people_email", table_name="people")
    op.drop_table("people")
    sa.Enum(name="followupstate").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="commitmentstatus").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="resolutionstatus").drop(op.get_bind(), checkfirst=True)
