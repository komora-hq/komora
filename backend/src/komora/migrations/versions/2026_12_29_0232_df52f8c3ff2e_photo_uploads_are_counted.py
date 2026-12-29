"""photo uploads are counted"""

import sqlalchemy as sa
from alembic import op

revision = "df52f8c3ff2e"
down_revision = "676945d79f59"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Alembic changes the column's length, but not the check of its values.
    op.drop_constraint(op.f("ck_uses_use_kind"), "uses", type_="check")
    op.alter_column(
        "uses",
        "kind",
        existing_type=sa.VARCHAR(length=8),
        type_=sa.VARCHAR(length=12),
        existing_nullable=False,
    )
    op.create_check_constraint(
        op.f("ck_uses_use_kind"), "uses", "kind IN ('photo_ai', 'photo_upload')"
    )


def downgrade() -> None:
    op.execute("DELETE FROM uses WHERE kind = 'photo_upload'")
    op.drop_constraint(op.f("ck_uses_use_kind"), "uses", type_="check")
    op.alter_column(
        "uses",
        "kind",
        existing_type=sa.VARCHAR(length=12),
        type_=sa.VARCHAR(length=8),
        existing_nullable=False,
    )
    op.create_check_constraint(op.f("ck_uses_use_kind"), "uses", "kind IN ('photo_ai')")
