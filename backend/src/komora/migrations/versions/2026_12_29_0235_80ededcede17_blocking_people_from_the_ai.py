"""blocking people from the ai"""

import sqlalchemy as sa
from alembic import op

revision = "80ededcede17"
down_revision = "df52f8c3ff2e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("ai_blocked", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "ai_blocked")
