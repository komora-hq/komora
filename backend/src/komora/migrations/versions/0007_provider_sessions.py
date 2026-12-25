"""the identity provider's session, so that it can end Komora's"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("login_sessions", sa.Column("provider_session", sa.String(), nullable=True))
    op.create_index(
        op.f("ix_login_sessions_provider_session"), "login_sessions", ["provider_session"]
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_login_sessions_provider_session"), table_name="login_sessions")
    op.drop_column("login_sessions", "provider_session")
