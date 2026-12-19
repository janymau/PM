"""anonymous audience analytics events (unique visitors, page views, searches)

Revision ID: 0007_analytics_events
Revises: 0006_catalog_suggestions
Create Date: 2026-12-13
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_analytics_events"
down_revision: Union[str, None] = "0006_catalog_suggestions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "analytics_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("visitor_id", sa.Text(), nullable=False),
        sa.Column("event", sa.Text(), nullable=False),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.CheckConstraint(
            "event IN ('pageview','search','booking','favorite','subscribe','assistant')",
            name="ck_analytics_event",
        ),
    )
    op.create_index("idx_analytics_created", "analytics_events", ["created_at"])
    op.create_index("idx_analytics_visitor", "analytics_events", ["visitor_id", "created_at"])
    op.create_index("idx_analytics_event", "analytics_events", ["event", "created_at"])


def downgrade() -> None:
    op.drop_index("idx_analytics_event", table_name="analytics_events")
    op.drop_index("idx_analytics_visitor", table_name="analytics_events")
    op.drop_index("idx_analytics_created", table_name="analytics_events")
    op.drop_table("analytics_events")
