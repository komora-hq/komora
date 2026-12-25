"""notifications through Telegram"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("telegram_chat", sa.BigInteger(), nullable=True))
    op.add_column("users", sa.Column("telegram_code", sa.String(), nullable=True))
    op.add_column(
        "users", sa.Column("telegram_code_expires_at", sa.DateTime(timezone=True), nullable=True)
    )
    for name in ("telegram_loans", "telegram_requests"):
        op.add_column(
            "users", sa.Column(name, sa.Boolean(), server_default=sa.true(), nullable=False)
        )
    op.create_unique_constraint(op.f("uq_users_telegram_chat"), "users", ["telegram_chat"])
    op.create_unique_constraint(op.f("uq_users_telegram_code"), "users", ["telegram_code"])
    op.add_column(
        "notifications", sa.Column("telegrammed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_index(
        "ix_notifications_to_telegram",
        "notifications",
        ["id"],
        postgresql_where=sa.text("telegrammed_at IS NULL AND read_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "ix_notifications_to_telegram",
        table_name="notifications",
        postgresql_where=sa.text("telegrammed_at IS NULL AND read_at IS NULL"),
    )
    op.drop_column("notifications", "telegrammed_at")
    op.drop_constraint(op.f("uq_users_telegram_code"), "users", type_="unique")
    op.drop_constraint(op.f("uq_users_telegram_chat"), "users", type_="unique")
    for name in (
        "telegram_requests",
        "telegram_loans",
        "telegram_code_expires_at",
        "telegram_code",
        "telegram_chat",
    ):
        op.drop_column("users", name)
