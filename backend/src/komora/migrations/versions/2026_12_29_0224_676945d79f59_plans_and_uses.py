"""plans and uses"""

import sqlalchemy as sa
from alembic import op

revision = "676945d79f59"
down_revision = "f01f0871904c"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "uses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column(
            "kind",
            sa.Enum("photo_ai", name="use_kind", native_enum=False, create_constraint=True),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_uses_user_id"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_uses")),
    )
    op.create_index("ix_uses_kind_created_at", "uses", ["kind", "created_at"], unique=False)
    op.create_index(
        "ix_uses_user_id_kind_created_at", "uses", ["user_id", "kind", "created_at"], unique=False
    )
    op.add_column(
        "communities",
        sa.Column(
            "plan",
            sa.Enum(
                "free", "plus", "unlimited", name="plan", native_enum=False, create_constraint=True
            ),
            server_default="unlimited",
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("communities", "plan")
    op.drop_index("ix_uses_user_id_kind_created_at", table_name="uses")
    op.drop_index("ix_uses_kind_created_at", table_name="uses")
    op.drop_table("uses")
