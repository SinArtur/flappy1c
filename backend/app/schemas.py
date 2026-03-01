from __future__ import annotations

from pydantic import BaseModel, Field


class ScoreSubmitRequest(BaseModel):
    score: int = Field(ge=0)
    initData: str = Field(min_length=1, max_length=8192)


class ScoreSubmitResponse(BaseModel):
    accepted: bool
    reason: str
    new_record: bool
    best_score: int
    publish_queued: bool


class LeaderboardEntry(BaseModel):
    rank: int
    user_id: int
    display_name: str
    username: str | None
    score: int


class LeaderboardResponse(BaseModel):
    limit: int
    total: int
    items: list[LeaderboardEntry]


class PublishTopRequest(BaseModel):
    force: bool = True


class PublishTopResponse(BaseModel):
    ok: bool
    status: str
    detail: str
    message_id: int | None = None

