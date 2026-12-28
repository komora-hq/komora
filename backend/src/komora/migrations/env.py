"""Alembic's entry point. The database address comes from the app's own settings."""

import os
from typing import Any
from typing import Literal

from alembic import context
from alembic.autogenerate.api import AutogenContext
from pgvector.sqlalchemy import HALFVEC
from sqlalchemy import create_engine

from komora.models import Base


def render_item(kind: str, thing: Any, autogen: AutogenContext) -> str | Literal[False]:
    """Write pgvector's columns so that new migration files import what they use."""
    if kind == "type" and isinstance(thing, HALFVEC):
        autogen.imports.add("from pgvector.sqlalchemy import HALFVEC")
        return f"HALFVEC({thing.dim or ''})"
    return False


engine = create_engine(os.environ["KOMORA_DATABASE_URL"])
with engine.connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        compare_type=True,
        render_item=render_item,
    )
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
