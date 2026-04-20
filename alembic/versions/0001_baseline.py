"""baseline schema

Revision ID: 0001_baseline
Revises:
Create Date: 2026-04-20 00:00:00
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0001_baseline"
down_revision: str | None = None
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "sources",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("url", sa.String()),
        sa.Column("script_path", sa.String(), nullable=False, unique=True),
        sa.Column("cron_expr", sa.String(), nullable=False),
        sa.Column("criteria", sa.String()),
        sa.Column("active", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.String(), nullable=False),
    )

    op.create_table(
        "events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "source_id", sa.Integer(), sa.ForeignKey("sources.id"), nullable=False
        ),
        sa.Column("title", sa.String()),
        sa.Column("url", sa.String()),
        sa.Column("content_hash", sa.String()),
        sa.Column("score", sa.Integer()),
        sa.Column("summary", sa.Text()),
        sa.Column("alerted", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.String(), nullable=False),
    )
    op.create_index("idx_events_source", "events", ["source_id"])
    op.create_index("idx_events_alerted", "events", ["alerted", "created_at"])

    op.create_table(
        "pending_alerts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("event_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("sent_at", sa.String()),
    )
    op.create_index("idx_pending_unsent", "pending_alerts", ["sent_at", "id"])

    op.create_table(
        "memories",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.String(), nullable=False),
    )

    op.create_table(
        "llm_usage",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column("context", sa.String(), nullable=False),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("tokens_in", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tokens_out", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
        sa.Column("latency_ms", sa.Integer()),
    )
    op.create_index("idx_usage_created", "llm_usage", ["created_at"])
    op.create_index("idx_usage_context", "llm_usage", ["context", "created_at"])


def downgrade() -> None:
    op.drop_table("llm_usage")
    op.drop_table("memories")
    op.drop_index("idx_pending_unsent", table_name="pending_alerts")
    op.drop_table("pending_alerts")
    op.drop_index("idx_events_alerted", table_name="events")
    op.drop_index("idx_events_source", table_name="events")
    op.drop_table("events")
    op.drop_table("sources")
