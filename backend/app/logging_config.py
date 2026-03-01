from __future__ import annotations

import logging

from app.config import settings


def setup_logging() -> None:
    level_name = settings.LOG_LEVEL.upper().strip()
    level = getattr(logging, level_name, logging.INFO)

    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

