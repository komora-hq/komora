"""Database sessions for request handlers."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession


async def get_db(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.db() as session:
        yield session


Db = Annotated[AsyncSession, Depends(get_db, scope="function")]
"""A database session. Handlers that change something must commit.

It ends before the response is sent, so that a slow phone does not keep a connection busy.
"""
