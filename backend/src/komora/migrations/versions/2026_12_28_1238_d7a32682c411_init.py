"""The database as it was when Komora went into its first release: phases 1 to 3."""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import HALFVEC
from sqlalchemy.dialects import postgresql

revision = "d7a32682c411"
down_revision = None
branch_labels = None
depends_on = None

# The dictionary files are part of docker/postgres. Every kind of apostrophe becomes ʼ in them, as
# it does in WORDS below, because PostgreSQL only knows that one as a letter.
UKRAINIAN_SEARCH = """
CREATE TEXT SEARCH DICTIONARY ukrainian_forms
  (TEMPLATE = ispell, DictFile = uk_ua, AffFile = uk_ua, StopWords = ukrainian);
CREATE TEXT SEARCH DICTIONARY ukrainian_other (TEMPLATE = simple, StopWords = ukrainian);
CREATE TEXT SEARCH CONFIGURATION ukrainian (PARSER = default);
ALTER TEXT SEARCH CONFIGURATION ukrainian
  ADD MAPPING FOR word, hword, hword_part WITH ukrainian_forms, ukrainian_other;
ALTER TEXT SEARCH CONFIGURATION ukrainian
  ADD MAPPING FOR asciiword, asciihword, hword_asciipart WITH english_stem;
ALTER TEXT SEARCH CONFIGURATION ukrainian
  ADD MAPPING FOR int, uint, float, sfloat, version, numword, numhword, hword_numpart WITH simple;
"""


WORDS = """
    setweight(to_tsvector('ukrainian', translate(title, '''’`', 'ʼʼʼ')), 'A')
    || setweight(to_tsvector('simple', translate(title, '''’`', 'ʼʼʼ')), 'A')
    || setweight(to_tsvector('ukrainian', translate(other_names, '''’`', 'ʼʼʼ')), 'B')
    || setweight(to_tsvector('simple', translate(other_names, '''’`', 'ʼʼʼ')), 'B')
    || setweight(to_tsvector('ukrainian', translate(description, '''’`', 'ʼʼʼ')), 'C')
"""

CATEGORIES = [
    ("tools", "Tools", "Інструменти", "drill, saw, ladder, hammer; дриль, пилка, драбина, ремонт"),
    ("garden", "Garden", "Сад і город", "lawn mower, shovel; газонокосарка, лопата, полив"),
    ("kitchen", "Kitchen", "Кухня", "blender, pots, baking; блендер, посуд, випічка"),
    ("cleaning", "Cleaning", "Прибирання", "vacuum cleaner, steam cleaner; пилосос, миття"),
    (
        "home",
        "Furniture and home",
        "Меблі та дім",
        "folding bed, chairs, heater, iron; розкладне ліжко, стільці, обігрівач, праска",
    ),
    (
        "power",
        "Power and light",
        "Живлення та світло",
        "generator, power station, power bank, lamp; генератор, зарядна станція, павербанк, ліхтар",
    ),
    (
        "electronics",
        "Electronics",
        "Електроніка",
        "projector, camera, laptop, cables; проєктор, фотоапарат, ноутбук, кабелі",
    ),
    (
        "outdoors",
        "Camping and travel",
        "Туризм і подорожі",
        "tent, sleeping bag, suitcase; намет, спальник, валіза",
    ),
    ("sport", "Sport", "Спорт", "skis, ball, racket, weights; лижі, м'яч, ракетка, гантелі"),
    (
        "vehicles",
        "Bikes and cars",
        "Велосипеди й авто",
        "bicycle, bike pump, roof rack, car tools; велосипед, насос, багажник на дах",
    ),
    (
        "children",
        "For children",
        "Дітям",
        "pushchair, cot, car seat, toys; коляска, ліжечко, автокрісло, іграшки",
    ),
    ("games", "Games", "Ігри", "board games, puzzles, chess; настільні ігри, пазли, шахи"),
    ("books", "Books", "Книжки", "novels, textbooks, guides; романи, підручники, путівники"),
    ("music", "Music", "Музика", "guitar, keyboard, microphone; гітара, синтезатор, мікрофон"),
    (
        "party",
        "Parties and costumes",
        "Свята й костюми",
        "costume, decorations, formal clothes; костюм, прикраси, святковий одяг",
    ),
    ("health", "Health", "Здоров'я", "crutches, wheelchair, inhaler; милиці, візок, інгалятор"),
    ("pets", "Pets", "Тваринам", "pet carrier, leash, cage; переноска, повідець, клітка"),
    ("other", "Other", "Інше", "anything else; усе інше"),
]


def upgrade() -> None:
    # Only a superuser can add this one, so docker/create-databases.sh has already done it.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.execute(UKRAINIAN_SEARCH)
    categories = op.create_table(
        "categories",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("names", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("examples", sa.String(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_categories")),
    )
    op.bulk_insert(
        categories,
        [
            {"id": id, "names": {"en": en, "uk": uk}, "examples": examples, "position": position}
            for position, (id, en, uk, examples) in enumerate(CATEGORIES)
        ],
    )
    op.create_table(
        "communities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_communities")),
        sa.UniqueConstraint("slug", name=op.f("uq_communities_slug")),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("email", sa.String(), nullable=True),
        sa.Column("email_verified", sa.Boolean(), nullable=False),
        sa.Column("can_email", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("language", sa.String(), server_default="en", nullable=False),
        sa.Column("email_loans", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("email_requests", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("telegram_chat", sa.BigInteger(), nullable=True),
        sa.Column("telegram_code", sa.String(), nullable=True),
        sa.Column("telegram_code_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("telegram_loans", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "telegram_requests", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column("on_leaderboard", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("telegram_chat", name=op.f("uq_users_telegram_chat")),
        sa.UniqueConstraint("telegram_code", name=op.f("uq_users_telegram_code")),
    )
    op.create_index(
        "uq_users_verified_email",
        "users",
        ["email"],
        unique=True,
        postgresql_where="email_verified",
    )
    op.create_table(
        "identities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("issuer", sa.String(), nullable=False),
        sa.Column("subject", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_identities_user_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_identities")),
        sa.UniqueConstraint("issuer", "subject", name=op.f("uq_identities_issuer")),
    )
    op.create_index(op.f("ix_identities_user_id"), "identities", ["user_id"], unique=False)
    op.create_table(
        "invites",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("token", sa.String(), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("joined_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.ForeignKeyConstraint(
            ["community_id"],
            ["communities.id"],
            name=op.f("fk_invites_community_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            name=op.f("fk_invites_created_by_id"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_invites")),
        sa.UniqueConstraint("token", name=op.f("uq_invites_token")),
    )
    op.create_index(op.f("ix_invites_community_id"), "invites", ["community_id"], unique=False)
    op.create_table(
        "items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.String(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.String(), server_default="", nullable=False),
        sa.Column("other_names", sa.String(), server_default="", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "words",
            postgresql.TSVECTOR(),
            sa.Computed(
                WORDS,
                persisted=True,
            ),
            nullable=False,
        ),
        sa.Column("uses", sa.String(), nullable=True),
        sa.Column("meaning", HALFVEC(), nullable=True),
        sa.Column("meaning_model", sa.String(), nullable=True),
        sa.ForeignKeyConstraint(
            ["category_id"], ["categories.id"], name=op.f("fk_items_category_id")
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name=op.f("fk_items_owner_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_items")),
    )
    op.create_index(op.f("ix_items_owner_id"), "items", ["owner_id"], unique=False)
    op.create_index("ix_items_words", "items", ["words"], unique=False, postgresql_using="gin")
    op.create_table(
        "login_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("id_token", sa.String(), nullable=False),
        sa.Column("provider_session", sa.String(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_login_sessions_user_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_login_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_login_sessions_token_hash")),
    )
    op.create_index(
        op.f("ix_login_sessions_expires_at"), "login_sessions", ["expires_at"], unique=False
    )
    op.create_index(
        op.f("ix_login_sessions_provider_session"),
        "login_sessions",
        ["provider_session"],
        unique=False,
    )
    op.create_index(op.f("ix_login_sessions_user_id"), "login_sessions", ["user_id"], unique=False)
    op.create_table(
        "memberships",
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "role",
            sa.Enum(
                "owner", "admin", "member", name="role", native_enum=False, create_constraint=True
            ),
            nullable=False,
        ),
        sa.Column(
            "joined_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["community_id"],
            ["communities.id"],
            name=op.f("fk_memberships_community_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_memberships_user_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("community_id", "user_id", name=op.f("pk_memberships")),
    )
    op.create_index(op.f("ix_memberships_user_id"), "memberships", ["user_id"], unique=False)
    op.create_table(
        "requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("author_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("details", sa.String(), server_default="", nullable=False),
        sa.Column("needed_until", sa.Date(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["author_id"], ["users.id"], name=op.f("fk_requests_author_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["community_id"],
            ["communities.id"],
            name=op.f("fk_requests_community_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_requests")),
    )
    op.create_index(op.f("ix_requests_community_id"), "requests", ["community_id"], unique=False)
    op.create_table(
        "saved_settings",
        sa.Column("group", sa.String(), nullable=False),
        sa.Column("values", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "changed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("changed_by_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["changed_by_id"],
            ["users.id"],
            name=op.f("fk_saved_settings_changed_by_id"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("group", name=op.f("pk_saved_settings")),
    )
    op.create_table(
        "loans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("borrower_id", sa.Uuid(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "requested",
                "accepted",
                "declined",
                "cancelled",
                "returned",
                "expired",
                name="status",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        postgresql.ExcludeConstraint(
            (sa.column("item_id"), "="),
            (sa.column("borrower_id"), "="),
            (sa.text("daterange(starts_on, ends_on, '[]')"), "&&"),
            where=sa.text("status IN ('requested', 'accepted')"),
            using="gist",
            name="ex_loans_asked_twice",
        ),
        postgresql.ExcludeConstraint(
            (sa.column("item_id"), "="),
            (sa.text("daterange(starts_on, ends_on, '[]')"), "&&"),
            where=sa.text("status = 'accepted'"),
            using="gist",
            name="ex_loans_booked_twice",
        ),
        sa.CheckConstraint("starts_on <= ends_on", name=op.f("ck_loans_dates")),
        sa.ForeignKeyConstraint(
            ["borrower_id"], ["users.id"], name=op.f("fk_loans_borrower_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["item_id"], ["items.id"], name=op.f("fk_loans_item_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_loans")),
    )
    op.create_index(op.f("ix_loans_borrower_id"), "loans", ["borrower_id"], unique=False)
    op.create_index(op.f("ix_loans_item_id"), "loans", ["item_id"], unique=False)
    op.create_table(
        "offers",
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("by_owner", sa.Boolean(), nullable=False),
        sa.Column("kept_until", sa.Date(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["item_id"], ["items.id"], name=op.f("fk_offers_item_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["request_id"], ["requests.id"], name=op.f("fk_offers_request_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("request_id", "item_id", name=op.f("pk_offers")),
    )
    op.create_index(op.f("ix_offers_item_id"), "offers", ["item_id"], unique=False)
    op.create_table(
        "photos",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=True),
        sa.Column("position", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["item_id"], ["items.id"], name=op.f("fk_photos_item_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name=op.f("fk_photos_owner_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_photos")),
    )
    op.create_index(op.f("ix_photos_item_id"), "photos", ["item_id"], unique=False)
    op.create_index(op.f("ix_photos_owner_id"), "photos", ["owner_id"], unique=False)
    op.create_table(
        "shares",
        sa.Column("item_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column(
            "shared_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("compared_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["community_id"],
            ["communities.id"],
            name=op.f("fk_shares_community_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["item_id"], ["items.id"], name=op.f("fk_shares_item_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("item_id", "community_id", name=op.f("pk_shares")),
    )
    op.create_index(op.f("ix_shares_community_id"), "shares", ["community_id"], unique=False)
    op.create_table(
        "suggestions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.Uuid(), nullable=True),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("photos", sa.ARRAY(sa.Uuid()), nullable=False),
        sa.Column("title", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=False),
        sa.Column("category_id", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("reported_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("wrong", sa.ARRAY(sa.String()), server_default="{}", nullable=False),
        sa.Column("comment", sa.String(), server_default="", nullable=False),
        sa.ForeignKeyConstraint(
            ["category_id"], ["categories.id"], name=op.f("fk_suggestions_category_id")
        ),
        sa.ForeignKeyConstraint(
            ["item_id"], ["items.id"], name=op.f("fk_suggestions_item_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["owner_id"], ["users.id"], name=op.f("fk_suggestions_owner_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_suggestions")),
    )
    op.create_index(op.f("ix_suggestions_item_id"), "suggestions", ["item_id"], unique=False)
    op.create_index(op.f("ix_suggestions_owner_id"), "suggestions", ["owner_id"], unique=False)
    op.create_table(
        "loan_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("loan_id", sa.Uuid(), nullable=False),
        sa.Column("author_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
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
    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "kind",
            sa.Enum(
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
                name="kind",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("loan_id", sa.Uuid(), nullable=True),
        sa.Column("request_id", sa.Uuid(), nullable=True),
        sa.Column("item_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("emailed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("telegrammed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["actor_id"], ["users.id"], name=op.f("fk_notifications_actor_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["item_id"], ["items.id"], name=op.f("fk_notifications_item_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["loan_id"], ["loans.id"], name=op.f("fk_notifications_loan_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["request_id"],
            ["requests.id"],
            name=op.f("fk_notifications_request_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_notifications_user_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_notifications")),
    )
    op.create_index(
        "ix_notifications_to_email",
        "notifications",
        ["id"],
        unique=False,
        postgresql_where=sa.text("emailed_at IS NULL AND read_at IS NULL"),
    )
    op.create_index(
        "ix_notifications_to_telegram",
        "notifications",
        ["id"],
        unique=False,
        postgresql_where=sa.text("telegrammed_at IS NULL AND read_at IS NULL"),
    )
    op.create_index(
        "ix_notifications_user_id_created_at",
        "notifications",
        ["user_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "uq_notifications_reminder",
        "notifications",
        ["user_id", "loan_id", "kind"],
        unique=True,
        postgresql_where=sa.text("kind IN ('loan_due', 'loan_overdue')"),
    )
    op.create_index(
        "uq_notifications_unread_message",
        "notifications",
        ["user_id", "loan_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'loan_message' AND read_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_notifications_unread_message",
        table_name="notifications",
        postgresql_where=sa.text("kind = 'loan_message' AND read_at IS NULL"),
    )
    op.drop_index(
        "uq_notifications_reminder",
        table_name="notifications",
        postgresql_where=sa.text("kind IN ('loan_due', 'loan_overdue')"),
    )
    op.drop_index("ix_notifications_user_id_created_at", table_name="notifications")
    op.drop_index(
        "ix_notifications_to_telegram",
        table_name="notifications",
        postgresql_where=sa.text("telegrammed_at IS NULL AND read_at IS NULL"),
    )
    op.drop_index(
        "ix_notifications_to_email",
        table_name="notifications",
        postgresql_where=sa.text("emailed_at IS NULL AND read_at IS NULL"),
    )
    op.drop_table("notifications")
    op.drop_index(op.f("ix_loan_messages_loan_id"), table_name="loan_messages")
    op.drop_table("loan_messages")
    op.drop_index(op.f("ix_suggestions_owner_id"), table_name="suggestions")
    op.drop_index(op.f("ix_suggestions_item_id"), table_name="suggestions")
    op.drop_table("suggestions")
    op.drop_index(op.f("ix_shares_community_id"), table_name="shares")
    op.drop_table("shares")
    op.drop_index(op.f("ix_photos_owner_id"), table_name="photos")
    op.drop_index(op.f("ix_photos_item_id"), table_name="photos")
    op.drop_table("photos")
    op.drop_index(op.f("ix_offers_item_id"), table_name="offers")
    op.drop_table("offers")
    op.drop_index(op.f("ix_loans_item_id"), table_name="loans")
    op.drop_index(op.f("ix_loans_borrower_id"), table_name="loans")
    op.drop_table("loans")
    op.drop_table("saved_settings")
    op.drop_index(op.f("ix_requests_community_id"), table_name="requests")
    op.drop_table("requests")
    op.drop_index(op.f("ix_memberships_user_id"), table_name="memberships")
    op.drop_table("memberships")
    op.drop_index(op.f("ix_login_sessions_user_id"), table_name="login_sessions")
    op.drop_index(op.f("ix_login_sessions_provider_session"), table_name="login_sessions")
    op.drop_index(op.f("ix_login_sessions_expires_at"), table_name="login_sessions")
    op.drop_table("login_sessions")
    op.drop_index("ix_items_words", table_name="items", postgresql_using="gin")
    op.drop_index(op.f("ix_items_owner_id"), table_name="items")
    op.drop_table("items")
    op.drop_index(op.f("ix_invites_community_id"), table_name="invites")
    op.drop_table("invites")
    op.drop_index(op.f("ix_identities_user_id"), table_name="identities")
    op.drop_table("identities")
    op.drop_index("uq_users_verified_email", table_name="users", postgresql_where="email_verified")
    op.drop_table("users")
    op.drop_table("communities")
    op.drop_table("categories")
    op.execute("DROP TEXT SEARCH CONFIGURATION ukrainian")
    op.execute("DROP TEXT SEARCH DICTIONARY ukrainian_forms, ukrainian_other")
    op.execute("DROP EXTENSION pg_trgm")
    op.execute("DROP EXTENSION btree_gist")
