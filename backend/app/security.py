from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qsl


class InitDataValidationError(Exception):
    pass


@dataclass(frozen=True)
class TelegramWebAppUser:
    id: int
    username: str | None
    first_name: str | None
    last_name: str | None


def _build_data_check_string(items: dict[str, str]) -> str:
    pairs = [f"{key}={value}" for key, value in sorted(items.items(), key=lambda x: x[0])]
    return "\n".join(pairs)


def validate_telegram_init_data(
    init_data: str,
    bot_token: str,
    max_age_sec: int,
) -> TelegramWebAppUser:
    if not init_data:
        raise InitDataValidationError("initData is empty")
    if not bot_token:
        raise InitDataValidationError("Telegram bot token is missing on server")

    parsed = dict(parse_qsl(init_data, keep_blank_values=True))
    provided_hash = parsed.pop("hash", None)
    if not provided_hash:
        raise InitDataValidationError("initData hash is missing")

    data_check_string = _build_data_check_string(parsed)
    secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    expected_hash = hmac.new(secret_key, data_check_string.encode("utf-8"), hashlib.sha256).hexdigest()

    if not hmac.compare_digest(expected_hash, provided_hash):
        raise InitDataValidationError("initData signature is invalid")

    auth_date_raw = parsed.get("auth_date")
    if not auth_date_raw:
        raise InitDataValidationError("auth_date is missing")

    try:
        auth_ts = int(auth_date_raw)
    except ValueError as exc:
        raise InitDataValidationError("auth_date is not an integer") from exc

    now_ts = int(time.time())
    if auth_ts > now_ts + 30:
        raise InitDataValidationError("auth_date is in the future")
    if now_ts - auth_ts > max_age_sec:
        raise InitDataValidationError("initData is expired")

    user_raw = parsed.get("user")
    if not user_raw:
        raise InitDataValidationError("user field is missing")

    try:
        user_obj: dict[str, Any] = json.loads(user_raw)
    except json.JSONDecodeError as exc:
        raise InitDataValidationError("user JSON is invalid") from exc

    user_id = user_obj.get("id")
    if not isinstance(user_id, int):
        raise InitDataValidationError("user.id is missing or invalid")

    username = user_obj.get("username")
    first_name = user_obj.get("first_name")
    last_name = user_obj.get("last_name")

    return TelegramWebAppUser(
        id=user_id,
        username=username if isinstance(username, str) else None,
        first_name=first_name if isinstance(first_name, str) else None,
        last_name=last_name if isinstance(last_name, str) else None,
    )

