from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Player


def resolve_display_name(user_id: int, username: str | None, first_name: str | None) -> str:
    if username:
        return f"@{username}"
    if first_name:
        return f"{first_name} ({user_id})"
    return f"Player {user_id % 10000:04d}"


def fetch_leaderboard(db: Session, limit: int) -> list[Player]:
    stmt = (
        select(Player)
        .where(Player.best_score > 0)
        .order_by(Player.best_score.desc(), Player.updated_at.asc(), Player.user_id.asc())
        .limit(limit)
    )
    return list(db.execute(stmt).scalars().all())


def count_ranked_players(db: Session) -> int:
    stmt = select(func.count()).select_from(Player).where(Player.best_score > 0)
    return int(db.execute(stmt).scalar_one())
