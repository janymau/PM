"""Account and opaque session tables."""
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from app.core.db import Base

accounts = sa.Table(
    "user_accounts", Base.metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("email", sa.String(254), nullable=False, unique=True),
    sa.Column("password_hash", sa.Text, nullable=False),
    sa.Column("activity", JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
)
sessions = sa.Table(
    "user_sessions", Base.metadata,
    sa.Column("token_hash", sa.String(64), primary_key=True),
    sa.Column("account_id", sa.String(36), sa.ForeignKey("user_accounts.id", ondelete="CASCADE"), nullable=False, index=True),
    sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False, index=True),
)
