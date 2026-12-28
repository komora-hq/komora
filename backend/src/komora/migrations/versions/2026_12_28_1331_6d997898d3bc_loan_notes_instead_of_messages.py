"""loan notes instead of messages"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "6d997898d3bc"
down_revision = "ad9b03eac045"
branch_labels = None
depends_on = None


KINDS = [
    "loan_requested",
    "loan_accepted",
    "loan_declined",
    "loan_taken",
    "loan_cancelled",
    "loan_left_community",
    "loan_due",
    "loan_overdue",
    "request_new",
    "request_offered",
    "request_matched",
]


def _allow(kinds: list[str]) -> None:
    """Alembic does not see the check that lists the kinds."""
    op.drop_constraint(op.f("ck_notifications_kind"), "notifications", type_="check")
    listed = ", ".join(f"'{kind}'" for kind in kinds)
    op.create_check_constraint(
        op.f("ck_notifications_kind"), "notifications", f"kind IN ({listed})"
    )


def upgrade() -> None:
    op.add_column("loans", sa.Column("note", sa.String(), server_default="", nullable=False))
    # What the borrower wrote first stays, as the note that came with the question.
    op.execute("""
        UPDATE loans SET note = first.text
        FROM (
            SELECT DISTINCT ON (loan_messages.loan_id) loan_messages.loan_id, loan_messages.text
            FROM loan_messages JOIN loans ON loans.id = loan_messages.loan_id
            WHERE loan_messages.author_id = loans.borrower_id
            ORDER BY loan_messages.loan_id, loan_messages.id
        ) AS first
        WHERE loans.id = first.loan_id
    """)
    op.execute("DELETE FROM notifications WHERE kind = 'loan_message'")
    op.drop_index(
        op.f("uq_notifications_unread_message"),
        table_name="notifications",
        postgresql_where="(((kind)::text = 'loan_message'::text) AND (read_at IS NULL))",
    )
    _allow(KINDS)
    op.drop_index(op.f("ix_loan_messages_loan_id"), table_name="loan_messages")
    op.drop_table("loan_messages")


def downgrade() -> None:
    op.create_table(
        "loan_messages",
        sa.Column("id", sa.UUID(), autoincrement=False, nullable=False),
        sa.Column("loan_id", sa.UUID(), autoincrement=False, nullable=False),
        sa.Column("author_id", sa.UUID(), autoincrement=False, nullable=False),
        sa.Column("text", sa.VARCHAR(), autoincrement=False, nullable=False),
        sa.Column(
            "created_at",
            postgresql.TIMESTAMP(timezone=True),
            server_default=sa.text("now()"),
            autoincrement=False,
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["author_id"], ["users.id"], name=op.f("fk_loan_messages_author_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["loan_id"], ["loans.id"], name=op.f("fk_loan_messages_loan_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_loan_messages")),
    )
    op.create_index(op.f("ix_loan_messages_loan_id"), "loan_messages", ["loan_id"], unique=False)
    op.execute("""
        INSERT INTO loan_messages (id, loan_id, author_id, text, created_at)
        SELECT gen_random_uuid(), id, borrower_id, note, created_at FROM loans WHERE note != ''
    """)
    _allow([*KINDS, "loan_message"])
    op.create_index(
        op.f("uq_notifications_unread_message"),
        "notifications",
        ["user_id", "loan_id"],
        unique=True,
        postgresql_where="(((kind)::text = 'loan_message'::text) AND (read_at IS NULL))",
    )
    op.drop_column("loans", "note")
