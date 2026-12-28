"""contact details"""

import sqlalchemy as sa
from alembic import op

revision = "f01f0871904c"
down_revision = "6d997898d3bc"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("phone", sa.String(), server_default="", nullable=False))
    op.add_column("users", sa.Column("telegram", sa.String(), server_default="", nullable=False))
    op.add_column("users", sa.Column("whatsapp", sa.String(), server_default="", nullable=False))


def downgrade() -> None:
    op.drop_column("users", "whatsapp")
    op.drop_column("users", "telegram")
    op.drop_column("users", "phone")
