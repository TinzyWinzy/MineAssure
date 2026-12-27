"""Align notification read_at index with the model definition."""

import sqlalchemy as sa

from alembic import op

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Migration 0017 created notifications.read_at but omitted the index
    # declared by Notification.read_at in app/models.py.
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_notifications_read_at ON notifications (read_at)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_notifications_read_at")
