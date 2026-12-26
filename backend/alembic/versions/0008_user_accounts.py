"""Private user accounts and sessions."""
from alembic import op
from app.models.accounts import accounts, sessions

revision = "0008_user_accounts"
down_revision = "0007_analytics_events"
branch_labels = None
depends_on = None


def upgrade():
    accounts.create(op.get_bind(), checkfirst=True)
    sessions.create(op.get_bind(), checkfirst=True)


def downgrade():
    sessions.drop(op.get_bind())
    accounts.drop(op.get_bind())
