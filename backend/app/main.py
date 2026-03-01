from __future__ import annotations

import hmac
import logging
from datetime import datetime, timedelta, timezone

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal, engine
from app.logging_config import setup_logging
from app.migrations import run_migrations
from app.models import Player, ScoreSubmission
from app.schemas import (
    LeaderboardEntry,
    LeaderboardResponse,
    PublishTopRequest,
    PublishTopResponse,
    ScoreSubmitRequest,
    ScoreSubmitResponse,
)
from app.security import InitDataValidationError, TelegramWebAppUser, validate_telegram_init_data
from app.services.leaderboard import count_ranked_players, fetch_leaderboard, resolve_display_name
from app.services.publisher import publish_top_job

setup_logging()
logger = logging.getLogger(__name__)

app = FastAPI(title=settings.APP_NAME)

allow_credentials = settings.cors_origins_list != ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=allow_credentials,
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_db() -> Session:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.on_event("startup")
def startup() -> None:
    run_migrations(engine)
    logger.info("Application started")


@app.exception_handler(InitDataValidationError)
async def init_data_exception_handler(_, exc: InitDataValidationError) -> JSONResponse:
    return JSONResponse(status_code=status.HTTP_401_UNAUTHORIZED, content={"detail": str(exc)})


@app.exception_handler(Exception)
async def unhandled_exception_handler(_, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled server error", exc_info=exc)
    return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, content={"detail": "Internal server error"})


def _record_submission(
    db: Session,
    *,
    user_id: int,
    score: int,
    accepted: bool,
    reason: str,
    created_at: datetime,
) -> None:
    db.add(
        ScoreSubmission(
            user_id=user_id,
            score=score,
            accepted=accepted,
            reason=reason,
            created_at=created_at,
        )
    )


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _get_or_create_player(db: Session, user: TelegramWebAppUser, now: datetime) -> Player:
    player = db.get(Player, user.id)
    if player is None:
        player = Player(
            user_id=user.id,
            username=user.username,
            first_name=user.first_name,
            display_name=resolve_display_name(user.id, user.username, user.first_name),
            best_score=0,
            created_at=now,
            updated_at=now,
        )
        db.add(player)
        db.flush()
        return player

    new_display_name = resolve_display_name(user.id, user.username, user.first_name)

    if player.username != user.username:
        player.username = user.username
    if player.first_name != user.first_name:
        player.first_name = user.first_name
    if player.display_name != new_display_name:
        player.display_name = new_display_name

    return player


def _validate_score_range(score: int) -> None:
    if score < settings.SCORE_MIN or score > settings.SCORE_MAX:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Score out of range [{settings.SCORE_MIN}, {settings.SCORE_MAX}]",
        )


def _check_submission_limits(db: Session, player: Player, now: datetime) -> None:
    last_submit_at = _as_utc(player.last_score_submit_at)
    if last_submit_at:
        elapsed = (now - last_submit_at).total_seconds()
        if elapsed < settings.SCORE_SUBMIT_MIN_INTERVAL_SEC:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many submissions. Wait {settings.SCORE_SUBMIT_MIN_INTERVAL_SEC}s between requests.",
            )

    minute_ago = now - timedelta(minutes=1)
    recent_stmt = (
        select(func.count())
        .select_from(ScoreSubmission)
        .where(ScoreSubmission.user_id == player.user_id, ScoreSubmission.created_at >= minute_ago)
    )
    recent_count = int(db.execute(recent_stmt).scalar_one())
    if recent_count >= settings.SCORE_SUBMIT_MAX_PER_MINUTE:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many submissions in 1 minute. Limit is {settings.SCORE_SUBMIT_MAX_PER_MINUTE}.",
        )


def _check_score_sanity(player: Player, score: int, now: datetime) -> None:
    if score <= player.best_score:
        return
    best_updated_at = _as_utc(player.best_score_updated_at)
    if player.best_score <= 0 or not best_updated_at:
        return

    elapsed = max((now - best_updated_at).total_seconds(), 1.0)
    max_allowed = player.best_score + settings.SCORE_MAX_DELTA_BASE + int(
        elapsed * settings.SCORE_MAX_INCREASE_PER_SEC
    )
    if score > max_allowed:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Score rejected by sanity check",
        )


@app.get("/health")
def health() -> dict[str, bool]:
    return {"ok": True}


@app.post("/api/score", response_model=ScoreSubmitResponse)
def submit_score(
    payload: ScoreSubmitRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> ScoreSubmitResponse:
    user = validate_telegram_init_data(
        init_data=payload.initData,
        bot_token=settings.TELEGRAM_BOT_TOKEN,
        max_age_sec=settings.TELEGRAM_WEBAPP_MAX_AGE_SEC,
    )

    now = datetime.now(timezone.utc)
    score = int(payload.score)
    player = _get_or_create_player(db, user, now)

    try:
        _validate_score_range(score)
        _check_submission_limits(db, player, now)
        _check_score_sanity(player, score, now)
    except HTTPException as exc:
        player.last_score_submit_at = now
        _record_submission(
            db,
            user_id=player.user_id,
            score=score,
            accepted=False,
            reason=exc.detail if isinstance(exc.detail, str) else "rejected",
            created_at=now,
        )
        db.commit()
        raise

    new_record = False
    if score > player.best_score:
        player.best_score = score
        player.best_score_updated_at = now
        player.updated_at = now
        new_record = True

    player.last_score_submit_at = now
    _record_submission(
        db,
        user_id=player.user_id,
        score=score,
        accepted=True,
        reason="new_record" if new_record else "accepted_no_record",
        created_at=now,
    )
    db.commit()

    publish_queued = False
    if new_record:
        publish_queued = True
        background_tasks.add_task(publish_top_job, False)

    return ScoreSubmitResponse(
        accepted=True,
        reason="new_record" if new_record else "accepted_no_record",
        new_record=new_record,
        best_score=player.best_score,
        publish_queued=publish_queued,
    )


@app.get("/api/leaderboard", response_model=LeaderboardResponse)
def get_leaderboard(
    limit: int = Query(
        default=settings.LEADERBOARD_DEFAULT_LIMIT,
        ge=1,
        le=settings.LEADERBOARD_MAX_LIMIT,
    ),
    db: Session = Depends(get_db),
) -> LeaderboardResponse:
    rows = fetch_leaderboard(db, limit)
    total = count_ranked_players(db)
    items = [
        LeaderboardEntry(
            rank=index,
            user_id=row.user_id,
            display_name=row.display_name,
            username=row.username,
            score=row.best_score,
        )
        for index, row in enumerate(rows, start=1)
    ]
    return LeaderboardResponse(limit=limit, total=total, items=items)


@app.post("/api/admin/publish-top", response_model=PublishTopResponse)
def publish_top(
    payload: PublishTopRequest,
    x_admin_secret: str | None = Header(default=None, alias="X-Admin-Secret"),
) -> PublishTopResponse:
    if not x_admin_secret or not hmac.compare_digest(x_admin_secret, settings.ADMIN_SECRET):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid admin secret")

    result = publish_top_job(force=payload.force)
    return PublishTopResponse(
        ok=result.ok,
        status=result.status,
        detail=result.detail,
        message_id=result.message_id,
    )
