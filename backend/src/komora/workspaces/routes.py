"""Workspaces, their members and the links that let people join."""

import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, StringConstraints
from sqlalchemy import ColumnElement, exists, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from komora.auth.sessions import CurrentUser, MaybeSession
from komora.db import Db
from komora.errors import ApiError, ErrorCode, Problem
from komora.models import Invite, Membership, Role, User, Workspace
from komora.workspaces.slugs import slugify

router = APIRouter(
    tags=["workspaces"],
    responses={status: {"model": Problem} for status in (401, 403, 404)},
)


class NewWorkspace(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class WorkspaceInfo(BaseModel):
    slug: str
    name: str
    role: Role
    member_count: int


class Member(BaseModel):
    id: UUID
    name: str
    role: Role
    joined_at: datetime


class NewInvite(BaseModel):
    expires_in_days: Literal[1, 7, 30] | None = 7
    """Empty for a link that works until someone turns it off."""


class InviteInfo(BaseModel):
    id: UUID
    url: str
    expires_at: datetime | None
    joined_count: int


class InvitePreview(BaseModel):
    workspace_name: str
    member_count: int
    already_member_of: str | None
    """The workspace's slug, if the person looking at the invite is already in it."""


async def _membership(slug: str, user: CurrentUser, db: Db) -> Membership:
    membership: Membership | None = await db.scalar(
        select(Membership)
        .join(Membership.workspace)
        .options(joinedload(Membership.workspace))
        .where(Workspace.slug == slug, Membership.user_id == user.id)
    )
    if membership is None:
        # The same answer whether or not the workspace exists, so outsiders cannot probe for names.
        raise ApiError(404, ErrorCode.NOT_FOUND)
    return membership


CurrentMembership = Annotated[Membership, Depends(_membership)]


async def _admin_membership(membership: CurrentMembership) -> Membership:
    if membership.role not in (Role.OWNER, Role.ADMIN):
        raise ApiError(403, ErrorCode.FORBIDDEN)
    return membership


AdminMembership = Annotated[Membership, Depends(_admin_membership)]


async def _member_count(db: AsyncSession, workspace_id: UUID) -> int:
    count = (
        select(func.count()).select_from(Membership).where(Membership.workspace_id == workspace_id)
    )
    return await db.scalar(count) or 0


@router.get("/workspaces")
async def list_workspaces(user: CurrentUser, db: Db) -> list[WorkspaceInfo]:
    others = Membership.__table__.alias()
    count = (
        select(func.count())
        .select_from(others)
        .where(others.c.workspace_id == Workspace.id)
        .scalar_subquery()
    )
    rows = await db.execute(
        select(Workspace, Membership.role, count)
        .join(Membership, Membership.workspace_id == Workspace.id)
        .where(Membership.user_id == user.id)
        .order_by(func.lower(Workspace.name), Workspace.id)
    )
    return [
        WorkspaceInfo(slug=workspace.slug, name=workspace.name, role=role, member_count=members)
        for workspace, role, members in rows
    ]


@router.post("/workspaces", status_code=201)
async def create_workspace(body: NewWorkspace, user: CurrentUser, db: Db) -> WorkspaceInfo:
    base = slug = slugify(body.name)
    while True:
        workspace_id = await db.scalar(
            insert(Workspace)
            .values(slug=slug, name=body.name)
            .on_conflict_do_nothing(index_elements=[Workspace.slug])
            .returning(Workspace.id)
        )
        if workspace_id:
            break
        slug = f"{base}-{secrets.token_hex(2)}"
    db.add(Membership(workspace_id=workspace_id, user_id=user.id, role=Role.OWNER))
    await db.commit()
    return WorkspaceInfo(slug=slug, name=body.name, role=Role.OWNER, member_count=1)


@router.get("/workspaces/{slug}")
async def get_workspace(membership: CurrentMembership, db: Db) -> WorkspaceInfo:
    return WorkspaceInfo(
        slug=membership.workspace.slug,
        name=membership.workspace.name,
        role=membership.role,
        member_count=await _member_count(db, membership.workspace_id),
    )


@router.get("/workspaces/{slug}/members")
async def list_members(membership: CurrentMembership, db: Db) -> list[Member]:
    rows = await db.execute(
        select(User.id, User.name, Membership.role, Membership.joined_at)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.workspace_id == membership.workspace_id)
        .order_by(func.lower(User.name), User.id)
    )
    return [
        Member(id=id, name=name, role=role, joined_at=joined) for id, name, role, joined in rows
    ]


def _is_usable() -> ColumnElement[bool]:
    return Invite.revoked_at.is_(None) & or_(
        Invite.expires_at.is_(None), Invite.expires_at > func.now()
    )


def _invite_info(request: Request, invite: Invite) -> InviteInfo:
    return InviteInfo(
        id=invite.id,
        url=f"{request.app.state.settings.public_url}/join/{invite.token}",
        expires_at=invite.expires_at,
        joined_count=invite.joined_count,
    )


@router.get("/workspaces/{slug}/invites")
async def list_invites(request: Request, membership: AdminMembership, db: Db) -> list[InviteInfo]:
    invites = await db.scalars(
        select(Invite)
        .where(Invite.workspace_id == membership.workspace_id, _is_usable())
        .order_by(Invite.id.desc())
    )
    return [_invite_info(request, invite) for invite in invites]


@router.post("/workspaces/{slug}/invites", status_code=201)
async def create_invite(
    request: Request, body: NewInvite, membership: AdminMembership, user: CurrentUser, db: Db
) -> InviteInfo:
    lifetime = timedelta(days=body.expires_in_days) if body.expires_in_days else None
    invite = Invite(
        workspace_id=membership.workspace_id,
        token=secrets.token_urlsafe(16),
        created_by_id=user.id,
        expires_at=datetime.now(UTC) + lifetime if lifetime else None,
        joined_count=0,
    )
    db.add(invite)
    await db.commit()
    return _invite_info(request, invite)


@router.delete("/workspaces/{slug}/invites/{invite_id}", status_code=204)
async def revoke_invite(invite_id: UUID, membership: AdminMembership, db: Db) -> None:
    await db.execute(
        update(Invite)
        .where(
            Invite.id == invite_id,
            Invite.workspace_id == membership.workspace_id,
            Invite.revoked_at.is_(None),
        )
        .values(revoked_at=func.now())
    )
    await db.commit()


@router.get("/invites/{token}")
async def preview_invite(token: str, session: MaybeSession, db: Db) -> InvitePreview:
    """What an invite is for. Works before signing in, so people know what they are joining."""
    workspace: Workspace | None = await db.scalar(
        select(Workspace)
        .join(Invite, Invite.workspace_id == Workspace.id)
        .where(Invite.token == token, _is_usable())
    )
    if workspace is None:
        raise ApiError(404, ErrorCode.INVITE_INVALID)
    is_member = session is not None and await db.scalar(
        select(
            exists().where(
                Membership.workspace_id == workspace.id, Membership.user_id == session.user_id
            )
        )
    )
    return InvitePreview(
        workspace_name=workspace.name,
        member_count=await _member_count(db, workspace.id),
        already_member_of=workspace.slug if is_member else None,
    )


@router.post("/invites/{token}/accept")
async def accept_invite(token: str, user: CurrentUser, db: Db) -> WorkspaceInfo:
    invite: Invite | None = await db.scalar(
        select(Invite)
        .options(joinedload(Invite.workspace, innerjoin=True))
        .where(Invite.token == token, _is_usable())
    )
    if invite is None:
        raise ApiError(404, ErrorCode.INVITE_INVALID)
    joined = await db.scalar(
        insert(Membership)
        .values(workspace_id=invite.workspace_id, user_id=user.id, role=Role.MEMBER)
        .on_conflict_do_nothing()
        .returning(Membership.user_id)
    )
    if joined:
        await db.execute(
            update(Invite)
            .where(Invite.id == invite.id)
            .values(joined_count=Invite.joined_count + 1)
        )
    await db.commit()
    membership = await db.get_one(Membership, (invite.workspace_id, user.id))
    return WorkspaceInfo(
        slug=invite.workspace.slug,
        name=invite.workspace.name,
        role=membership.role,
        member_count=await _member_count(db, invite.workspace_id),
    )
