"""loans that nobody answered in time"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

BEFORE = "'requested', 'accepted', 'declined', 'cancelled', 'returned'"


def _allow(statuses: str) -> None:
    op.drop_constraint(op.f("ck_loans_status"), "loans")
    op.create_check_constraint(op.f("ck_loans_status"), "loans", f"status IN ({statuses})")


def upgrade() -> None:
    _allow(f"{BEFORE}, 'expired'")


def downgrade() -> None:
    op.execute("UPDATE loans SET status = 'cancelled' WHERE status = 'expired'")
    _allow(BEFORE)
