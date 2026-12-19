"""Members and invites (§16.2, §18.2): roles map to access tags; invite links last 7 days."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import ALL_TAGS, ROLE_TAGS, effective_tags
from app.api.errors import AppError
from app.db.models import AuthSession, Invite, Member, Org, User, new_id
from app.services.common import audit

INVITE_TTL = timedelta(days=7)
INVITABLE_ROLES = ("admin", "ca", "viewer", "custom")
ROLES = ("founder", "admin", "ca", "viewer", "custom")
ROLE_LABELS = {"founder": "Owner", "admin": "Admin", "ca": "Finance", "viewer": "Viewer", "custom": "Custom"}


def _aware(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def normalise_role_tags(role: str, access_tags: Optional[list[str]]) -> tuple[str, list[str]]:
    """Role + explicit tags -> (role, tags). Tags that differ from the role default make the role 'custom'."""
    if role not in ROLES:
        raise AppError("validation_error", f"role must be one of {ROLES}", status=422, details={"role": role})
    if access_tags is None:
        if role == "custom":
            raise AppError("validation_error", "custom role needs access_tags", status=422)
        return role, []
    unknown = [t for t in access_tags if t not in ALL_TAGS]
    if unknown:
        raise AppError("validation_error", f"unknown access tags {unknown}", status=422,
                       details={"allowed": list(ALL_TAGS)})
    tags = [t for t in ALL_TAGS if t in set(access_tags)]
    if not tags:
        raise AppError("validation_error", "at least one access tag is required", status=422)
    if role != "custom" and set(tags) == set(ROLE_TAGS.get(role, ())):
        return role, []
    if role == "founder":
        raise AppError("validation_error", "the founder always has every tag", status=422)
    return "custom", tags


def member_view(session: Session, member: Member) -> dict[str, Any]:
    user = session.get(User, member.user_id)
    return {
        "id": member.id,
        "user_id": member.user_id,
        "name": member.display_name or (user.name if user else None),
        "email": user.email if user else None,
        "role": member.role,
        "role_label": ROLE_LABELS.get(member.role, member.role),
        "access_tags": [t for t in ALL_TAGS if t in effective_tags(member)],
        "custom": member.role == "custom" or bool(member.access_tags),
        "status": member.status,
    }


def list_members(session: Session, org: Org) -> list[dict[str, Any]]:
    rows = session.scalars(
        select(Member).where(Member.org_id == org.id).order_by(Member.created_at, Member.id)
    )
    return [member_view(session, m) for m in rows]


def invite_view(invite: Invite) -> dict[str, Any]:
    return {
        "id": invite.id,
        "email": invite.email,
        "role": invite.role,
        "access_tags": list(invite.access_tags or []) or list(ROLE_TAGS.get(invite.role, ())),
        "token": invite.token,
        "invite_path": f"/invites/{invite.token}",
        "status": invite.status,
        "expires_at": _aware(invite.expires_at).isoformat() if invite.expires_at else None,
    }


def create_invite(
    session: Session, org: Org, actor: Member, email: str, role: str, access_tags: Optional[list[str]] = None,
) -> dict[str, Any]:
    """Create a 7-day invite. Nothing is emailed: the link is returned for the founder to share."""
    email = (email or "").strip().lower()
    if "@" not in email:
        raise AppError("validation_error", "a valid email is required", status=422, details={"field": "email"})
    if role not in INVITABLE_ROLES:
        raise AppError("validation_error", f"role must be one of {INVITABLE_ROLES}", status=422)
    role, tags = normalise_role_tags(role, access_tags)
    invite = Invite(
        id=new_id("invt"), org_id=org.id, email=email, role=role, access_tags=tags,
        invited_by=actor.id, expires_at=datetime.now(timezone.utc) + INVITE_TTL, status="pending",
    )
    session.add(invite)
    session.flush()
    audit(session, org.id, actor.user_id, "invite.create", "invite", invite.id,
          f"Invited {email} as {ROLE_LABELS.get(role, role)}", {"role": role, "access_tags": tags})
    return invite_view(invite)


def accept_invite(
    session: Session, token: str, name: Optional[str] = None, user: Optional[User] = None,
) -> dict[str, Any]:
    """Accept an invite: create/find the user, add the member, return a bearer token."""
    invite = session.scalar(select(Invite).where(Invite.token == token))
    if invite is None:
        raise AppError("not_found", "Invite not found", status=404)
    if invite.status != "pending":
        raise AppError("invite_used", "Invite has already been used or revoked", status=409)
    if invite.expires_at is not None and _aware(invite.expires_at) < datetime.now(timezone.utc):
        invite.status = "expired"
        session.flush()
        raise AppError("invite_expired", "Invite link has expired", status=410)
    org = session.get(Org, invite.org_id)
    if org is None or org.status in ("erased", "erasure_pending"):
        raise AppError("not_found", "Invite not found", status=404)
    if user is not None:
        if user.email and user.email.strip().lower() != (invite.email or "").strip().lower():
            raise AppError("forbidden", "This invite was sent to a different email address", status=403)
    else:
        invited = (invite.email or "").strip().lower()
        existing = session.scalars(select(User).where(func.lower(User.email) == invited)).first()
        if existing is not None:
            # Never mint a session for a pre-existing account without proof it is theirs.
            raise AppError("sign_in_required", "Sign in as the invited account to accept this invite",
                           status=401, details={"email": invite.email})
    if user is None:
        user = User(id=new_id("usr"), name=(name or invite.email.split("@")[0]).strip(), email=invite.email)
        session.add(user)
        session.flush()
    member = session.scalar(select(Member).where(Member.org_id == org.id, Member.user_id == user.id))
    if member is None:
        member = Member(id=new_id("mem"), org_id=org.id, user_id=user.id, role=invite.role,
                        access_tags=list(invite.access_tags or []), display_name=name or user.name)
        session.add(member)
    else:
        member.role, member.access_tags, member.status = invite.role, list(invite.access_tags or []), "active"
    invite.status = "accepted"
    session.flush()
    auth = AuthSession(user_id=user.id, org_id=org.id, member_id=member.id)
    session.add(auth)
    session.flush()
    audit(session, org.id, user.id, "invite.accept", "member", member.id,
          f"{member.display_name or user.name} joined as {ROLE_LABELS.get(member.role, member.role)}")
    return {"org_id": org.id, "member": member_view(session, member), "token": auth.token}


def update_member(
    session: Session, org: Org, actor: Member, member_id: str, changes: dict[str, Any],
) -> dict[str, Any]:
    """Change role / access tags / status. Edited tags make the member 'custom'. The last founder stays."""
    member = session.scalar(select(Member).where(Member.id == member_id, Member.org_id == org.id))
    if member is None:
        raise AppError("not_found", "Member not found", status=404)
    before = member_view(session, member)
    role = changes.get("role") or member.role
    if "access_tags" in changes and changes["access_tags"] is not None:
        new_role, tags = normalise_role_tags(role, changes["access_tags"])
    elif "role" in changes:
        new_role, tags = normalise_role_tags(role, None if role != "custom" else list(member.access_tags or []))
    else:
        new_role, tags = member.role, list(member.access_tags or [])
    status = changes.get("status") or member.status
    if status not in ("active", "removed"):
        raise AppError("validation_error", "status must be active or removed", status=422)
    if member.role == "founder" and (new_role != "founder" or status != "active"):
        founders = session.scalars(
            select(Member).where(Member.org_id == org.id, Member.role == "founder", Member.status == "active")
        ).all()
        if len(founders) <= 1:
            raise AppError("last_founder", "The organisation must keep at least one founder", status=409)
    if new_role == "founder" and actor.role != "founder":
        raise AppError("forbidden", "Only a founder can make another founder", status=403)
    member.role, member.access_tags, member.status = new_role, tags, status
    session.flush()
    after = member_view(session, member)
    audit(session, org.id, actor.user_id, "member.update", "member", member.id,
          f"Updated {after['name']}: {after['role_label']}", {"before": before, "after": after})
    return after
