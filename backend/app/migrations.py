from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine

from app.config import BASE_DIR


def _split_sql_statements(sql: str) -> list[str]:
    statements: list[str] = []
    chunk: list[str] = []

    for line in sql.splitlines():
        stripped = line.strip()
        if stripped.startswith("--"):
            continue
        chunk.append(line)

    cleaned = "\n".join(chunk)
    for part in cleaned.split(";"):
        stmt = part.strip()
        if stmt:
            statements.append(stmt)
    return statements


def run_migrations(engine: Engine) -> None:
    migrations_dir = BASE_DIR / "migrations"
    migration_files = sorted(migrations_dir.glob("*.sql"))
    if not migration_files:
        return

    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                  version VARCHAR(255) PRIMARY KEY,
                  applied_at TIMESTAMP NOT NULL
                )
                """
            )
        )
        rows = conn.execute(text("SELECT version FROM schema_migrations")).all()
        applied = {row[0] for row in rows}

        for file_path in migration_files:
            version = file_path.name
            if version in applied:
                continue
            sql = file_path.read_text(encoding="utf-8")
            for statement in _split_sql_statements(sql):
                conn.execute(text(statement))
            conn.execute(
                text("INSERT INTO schema_migrations (version, applied_at) VALUES (:version, :applied_at)"),
                {"version": version, "applied_at": datetime.now(timezone.utc)},
            )

