"""Database sessions for request handlers."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.db() as session:
        yield session


Db = Annotated[AsyncSession, Depends(get_db)]
"""A database session. Handlers that change something must commit."""
