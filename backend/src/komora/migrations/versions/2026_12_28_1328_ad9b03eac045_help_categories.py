"""help categories"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "ad9b03eac045"
down_revision = "c3830f0ea243"
branch_labels = None
depends_on = None


ORDER = [
    "tools",
    "garden",
    "kitchen",
    "cleaning",
    "home",
    "power",
    "electronics",
    "outdoors",
    "sport",
    "vehicles",
    "moving",
    "children",
    "games",
    "books",
    "music",
    "party",
    "health",
    "pets",
    "skills",
    "digital",
    "lessons",
    "recommendations",
    "together",
    "advice",
    "other",
]
"""Everything to borrow first, then help, and "other" last."""

NEW = [
    (
        "moving",
        "thing",
        "Moving and carrying",
        "Перевезення",
        "trailer, hand truck, pallets, crates, straps, roof box, moving boxes; причіп, візок, "
        "піддони, ящики, стяжки, автобокс, коробки для переїзду",
    ),
    (
        "skills",
        "help",
        "Skills and know-how",
        "Поради й навички",
        "bike and car care, gardening, cooking, preserving, repairs, house plants; догляд за "
        "велосипедом і авто, город, рецепти, консервація, ремонт, кімнатні рослини",
    ),
    (
        "digital",
        "help",
        "Digital help",
        "Цифрова допомога",
        "help with a phone or computer, Diia, online banking, online safety; допомога зі "
        "смартфоном і комп'ютером, Дія, банкінг, кібергігієна",
    ),
    (
        "lessons",
        "help",
        "Lessons",
        "Навчання",
        "language practice, music lessons, training plan, photography, video editing, drawing; "
        "мовна практика, уроки музики, план тренувань, фотографія, монтаж відео, малювання",
    ),
    (
        "recommendations",
        "help",
        "Recommendations",
        "Рекомендації",
        "trusted craftsmen and services, babysitters, moving and renting, travel documents, "
        "suppliers, agencies; перевірені майстри й сервіси, няні, переїзд і оренда, документи "
        "для подорожей, постачальники, агенції",
    ),
    (
        "together",
        "help",
        "Doing things together",
        "Разом",
        "clubs, running partner, hikes, workshops, volunteering, blood donation, industry "
        "events; клуби, партнер для бігу, походи, майстер-класи, волонтерство, донорство крові, "
        "галузеві події",
    ),
    (
        "advice",
        "help",
        "Professional advice",
        "Консультації",
        "finance, law, HR, procurement, IT, quality, document templates, market research; "
        "фінанси, право, HR, закупівлі, ІТ, якість, шаблони документів, дослідження ринку",
    ),
]

EXAMPLES = {
    "tools": (
        "drill, saw, ladder, hammer; дриль, пилка, драбина, ремонт",
        "drill, saw, ladder, hammer, measuring instruments, compressor; дриль, пилка, драбина, "
        "ремонт, вимірювальні прилади, компресор",
    ),
    "cleaning": (
        "vacuum cleaner, steam cleaner; пилосос, миття",
        "vacuum cleaner, steam cleaner, pressure washer; пилосос, миття, пароочисник, мийка "
        "високого тиску",
    ),
    "home": (
        "folding bed, chairs, heater, iron; розкладне ліжко, стільці, обігрівач, праска",
        "folding bed, chairs, shelves, heater, iron; розкладне ліжко, стільці, стелаж, "
        "обігрівач, праска",
    ),
    "electronics": (
        "projector, camera, laptop, cables; проєктор, фотоапарат, ноутбук, кабелі",
        "projector, camera, laptop, printer, monitor, speakers, cables; проєктор, фотоапарат, "
        "ноутбук, принтер, монітор, колонки, кабелі",
    ),
    "sport": (
        "skis, ball, racket, weights; лижі, м'яч, ракетка, гантелі",
        "skis, snowboard, SUP board, ball, racket, weights; лижі, сноуборд, SUP-дошка, м'яч, "
        "ракетка, гантелі",
    ),
    "party": (
        "costume, decorations, formal clothes; костюм, прикраси, святковий одяг",
        "costume, decorations, formal clothes, BBQ grill, roll-up banner, exhibition stand; "
        "костюм, прикраси, святковий одяг, мангал, ролап, виставковий стенд",
    ),
}

PARTY_NAMES = (
    {"en": "Parties and costumes", "uk": "Свята й костюми"},
    {"en": "Events and parties", "uk": "Свята й події"},
)

categories = sa.table(
    "categories",
    sa.column("id", sa.String),
    sa.column("names", postgresql.JSONB),
    sa.column("examples", sa.String),
    sa.column("position", sa.Integer),
    sa.column("kind", sa.String),
)


def _examples(new: bool) -> None:
    for id, texts in EXAMPLES.items():
        op.execute(
            categories.update().where(categories.c.id == id).values(examples=texts[int(new)])
        )
    op.execute(
        categories.update().where(categories.c.id == "party").values(names=PARTY_NAMES[int(new)])
    )


def upgrade() -> None:
    op.add_column(
        "categories",
        sa.Column(
            "kind",
            sa.Enum(
                "thing", "help", name="category_kind", native_enum=False, create_constraint=True
            ),
            server_default="thing",
            nullable=False,
        ),
    )
    op.bulk_insert(
        categories,
        [
            {
                "id": id,
                "kind": kind,
                "names": {"en": en, "uk": uk},
                "examples": examples,
                "position": ORDER.index(id),
            }
            for id, kind, en, uk, examples in NEW
        ],
    )
    for position, id in enumerate(ORDER):
        op.execute(categories.update().where(categories.c.id == id).values(position=position))
    _examples(new=True)


def downgrade() -> None:
    new = [id for id, *_ in NEW]
    # Things in the new categories move to "other", which was there before.
    for table in ("items", "suggestions"):
        op.execute(
            sa.table(table, sa.column("category_id", sa.String))
            .update()
            .where(sa.column("category_id").in_(new))
            .values(category_id="other")
        )
    op.execute(categories.delete().where(categories.c.id.in_(new)))
    old = [id for id in ORDER if id not in new]
    for position, id in enumerate(old):
        op.execute(categories.update().where(categories.c.id == id).values(position=position))
    _examples(new=False)
    op.drop_column("categories", "kind")
