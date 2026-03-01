from __future__ import annotations

import hashlib
import html
import logging
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal
from app.models import TopPostState
from app.services.leaderboard import fetch_leaderboard

logger = logging.getLogger(__name__)

_publish_lock = threading.Lock()


@dataclass
class PublishResult:
    ok: bool
    status: str
    detail: str
    message_id: int | None = None


class TelegramApiError(Exception):
    pass


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _telegram_call(method: str, payload: dict[str, Any]) -> Any:
    if not settings.TELEGRAM_BOT_TOKEN:
        raise TelegramApiError("TELEGRAM_BOT_TOKEN is empty")

    url = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}/{method}"
    response = httpx.post(url, json=payload, timeout=settings.TELEGRAM_API_TIMEOUT_SEC)

    try:
        body = response.json()
    except ValueError as exc:
        raise TelegramApiError(f"Telegram API returned non-JSON response for {method}") from exc

    if response.status_code != 200 or not body.get("ok", False):
        description = body.get("description", f"HTTP {response.status_code}")
        raise TelegramApiError(str(description))

    return body.get("result")


def _build_top_message(now_utc: datetime, top_size: int, rows: list[Any]) -> str:
    lines: list[str] = [f"<b>Top {top_size}</b>", ""]
    if not rows:
        lines.append("No scores yet.")
    else:
        for idx, player in enumerate(rows, start=1):
            safe_name = html.escape(player.display_name)
            lines.append(f"{idx}. {safe_name} - <b>{player.best_score}</b>")
    lines.append("")
    lines.append(f"Updated: {now_utc.strftime('%Y-%m-%d %H:%M:%S UTC')}")
    return "\n".join(lines)


def _get_state(db: Session) -> TopPostState:
    state = db.get(TopPostState, 1)
    if state is None:
        state = TopPostState(id=1, chat_id=settings.TELEGRAM_CHAT_ID or None)
        db.add(state)
        db.flush()
    return state


def _publish_top_in_transaction(db: Session, force: bool) -> PublishResult:
    state = _get_state(db)

    if settings.TELEGRAM_CHAT_ID and state.chat_id != settings.TELEGRAM_CHAT_ID:
        state.chat_id = settings.TELEGRAM_CHAT_ID

    chat_id = state.chat_id
    if not chat_id:
        return PublishResult(ok=False, status="skipped", detail="TELEGRAM_CHAT_ID is empty")
    if not settings.TELEGRAM_BOT_TOKEN:
        return PublishResult(ok=False, status="skipped", detail="TELEGRAM_BOT_TOKEN is empty")

    now = datetime.now(timezone.utc)
    last_published_at = _as_utc(state.last_published_at)
    if not force and last_published_at:
        elapsed = now - last_published_at
        if elapsed < timedelta(seconds=settings.TOP_PUBLISH_COOLDOWN_SEC):
            wait_sec = int(timedelta(seconds=settings.TOP_PUBLISH_COOLDOWN_SEC).total_seconds() - elapsed.total_seconds())
            return PublishResult(
                ok=True,
                status="cooldown",
                detail=f"Publish skipped by cooldown ({max(wait_sec, 0)}s left)",
                message_id=state.message_id,
            )

    rows = fetch_leaderboard(db, settings.TOP_SIZE)
    text = _build_top_message(now, settings.TOP_SIZE, rows)
    content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()

    if not force and state.last_content_hash == content_hash:
        return PublishResult(ok=True, status="no_changes", detail="Leaderboard did not change", message_id=state.message_id)

    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }

    action = "sent"
    message_id = state.message_id

    if state.message_id is not None:
        edit_payload = {**payload, "message_id": state.message_id}
        try:
            result = _telegram_call("editMessageText", edit_payload)
            if isinstance(result, dict) and isinstance(result.get("message_id"), int):
                message_id = int(result["message_id"])
            action = "edited"
        except TelegramApiError as exc:
            lower = str(exc).lower()
            if "message is not modified" in lower:
                state.last_published_at = now
                state.last_content_hash = content_hash
                db.commit()
                return PublishResult(
                    ok=True,
                    status="not_modified",
                    detail="Telegram message content is unchanged",
                    message_id=state.message_id,
                )
            if "message to edit not found" in lower or "message can't be edited" in lower:
                result = _telegram_call("sendMessage", payload)
                if isinstance(result, dict) and isinstance(result.get("message_id"), int):
                    message_id = int(result["message_id"])
                action = "sent_new"
            else:
                raise
    else:
        result = _telegram_call("sendMessage", payload)
        if isinstance(result, dict) and isinstance(result.get("message_id"), int):
            message_id = int(result["message_id"])

    state.chat_id = chat_id
    state.message_id = message_id
    state.last_published_at = now
    state.last_content_hash = content_hash
    db.commit()

    return PublishResult(
        ok=True,
        status=action,
        detail=f"Top post {action}",
        message_id=message_id,
    )


def publish_top_job(force: bool = False) -> PublishResult:
    locked = _publish_lock.acquire(blocking=False)
    if not locked:
        return PublishResult(ok=True, status="busy", detail="Another publish job is running")

    try:
        with SessionLocal() as db:
            return _publish_top_in_transaction(db, force=force)
    except TelegramApiError as exc:
        logger.exception("Telegram API error during top publish")
        return PublishResult(ok=False, status="telegram_error", detail=str(exc))
    except Exception as exc:  # noqa: BLE001
        logger.exception("Unexpected error during top publish")
        return PublishResult(ok=False, status="error", detail=str(exc))
    finally:
        _publish_lock.release()
