"""Ensure SQLAlchemy tables exist (for empty DBs after Prisma removal)."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import Base, engine
import app.db.models  # noqa: F401


async def main() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    print("Schema ready (create_all)")


if __name__ == "__main__":
    asyncio.run(main())
