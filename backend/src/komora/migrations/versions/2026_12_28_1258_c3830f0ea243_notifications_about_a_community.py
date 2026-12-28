"""notifications about a community"""

import sqlalchemy as sa
from alembic import op

revision = "c3830f0ea243"
down_revision = "d7a32682c411"
branch_labels = None
depends_on = None

KINDS = [
    "loan_requested",
    "loan_accepted",
    "loan_declined",
    "loan_taken",
    "loan_cancelled",
    "loan_message",
    "loan_due",
    "loan_overdue",
    "request_new",
    "request_offered",
    "request_matched",
]


def _allow(kinds: list[str], length: int) -> None:
    """Alembic sees a longer column, but not the check that lists the kinds."""
    op.drop_constraint(op.f("ck_notifications_kind"), "notifications", type_="check")
    op.alter_column(
        "notifications", "kind", type_=sa.VARCHAR(length=length), existing_nullable=False
    )
    listed = ", ".join(f"'{kind}'" for kind in kinds)
    op.create_check_constraint(
        op.f("ck_notifications_kind"), "notifications", f"kind IN ({listed})"
    )


def upgrade() -> None:
    op.add_column("notifications", sa.Column("community_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_notifications_community_id"),
        "notifications",
        "communities",
        ["community_id"],
        ["id"],
        ondelete="CASCADE",
    )
    _allow([*KINDS, "loan_left_community"], 19)


def downgrade() -> None:
    op.execute(
        "UPDATE notifications SET kind = 'loan_cancelled' WHERE kind = 'loan_left_community'"
    )
    _allow(KINDS, 15)
    op.drop_constraint(op.f("fk_notifications_community_id"), "notifications", type_="foreignkey")
    op.drop_column("notifications", "community_id")
