"""Ensure SQLAlchemy tables exist and apply lightweight column patches."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import Base, engine
import app.db.models  # noqa: F401

# create_all does not add columns to existing tables — keep a short patch list.
_COLUMN_PATCHES = [
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash VARCHAR",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verified_at TIMESTAMPTZ",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verification_token VARCHAR",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verification_expires_at TIMESTAMPTZ",
    "ALTER TABLE calendars ADD COLUMN IF NOT EXISTS webhook_subscription_id VARCHAR",
    "ALTER TABLE calendars ADD COLUMN IF NOT EXISTS webhook_resource_id VARCHAR",
    "ALTER TABLE calendars ADD COLUMN IF NOT EXISTS webhook_expires_at TIMESTAMPTZ",
    "ALTER TABLE calendars ADD COLUMN IF NOT EXISTS webhook_client_state VARCHAR",
    "CREATE EXTENSION IF NOT EXISTS vector",
]


async def main() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        for stmt in _COLUMN_PATCHES:
            try:
                await conn.execute(text(stmt))
            except Exception as exc:  # noqa: BLE001
                print(f"patch skipped: {stmt[:48]}… ({exc})")
    # Best-effort vector column for RAG
    try:
        async with engine.begin() as conn:
            await conn.execute(
                text(
                    "ALTER TABLE knowledge_chunks "
                    "ADD COLUMN IF NOT EXISTS embedding vector(1536)"
                )
            )
        print("pgvector column ready")
    except Exception as exc:  # noqa: BLE001
        print(f"pgvector column skipped: {exc}")
    print("Schema ready (create_all + patches)")


if __name__ == "__main__":
    asyncio.run(main())
