"""Small helpers shared by the collections-lane routers (no router here)."""

from __future__ import annotations

from app.db.models import Member, User


def actor_id(user: User) -> str:
    return user.id


def speaker(user: User, member: Member) -> str:
    """Who is speaking, for memory context (§11.3): 'Founder Rajesh'."""
    role = {"ca": "CA", "admin": "Admin"}.get(member.role, member.role.title())
    return f"{role} {user.name}"
