"""Alembic's entry point. The database address comes from the app's own settings."""

import os

from alembic import context
from sqlalchemy import create_engine

from komora.models import Base

engine = create_engine(os.environ["KOMORA_DATABASE_URL"])
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
