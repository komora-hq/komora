"""workspaces are now called communities"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _rename(old: str, new: str, old_plural: str, new_plural: str) -> None:
    op.rename_table(old_plural, new_plural)
    for name in ("pk_{}", "uq_{}_slug"):
        op.execute(
            f"ALTER TABLE {new_plural} RENAME CONSTRAINT"
            f" {name.format(old_plural)} TO {name.format(new_plural)}"
        )
    for table in ("invites", "memberships"):
        op.alter_column(table, f"{old}_id", new_column_name=f"{new}_id")
        op.execute(
            f"ALTER TABLE {table} RENAME CONSTRAINT fk_{table}_{old}_id TO fk_{table}_{new}_id"
        )
    op.execute(f"ALTER INDEX ix_invites_{old}_id RENAME TO ix_invites_{new}_id")


def upgrade() -> None:
    _rename("workspace", "community", "workspaces", "communities")


def downgrade() -> None:
    _rename("community", "workspace", "communities", "workspaces")
