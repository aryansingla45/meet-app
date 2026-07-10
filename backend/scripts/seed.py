"""Seed demo user for local development."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import Base, SessionLocal, engine
import app.db.models  # noqa: F401
from app.services.auth_service import ensure_dev_user


async def main() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as db:
        user = await ensure_dev_user(db)
        print(f"Seeded user {user.email} ({user.id})")


if __name__ == "__main__":
    asyncio.run(main())
