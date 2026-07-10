"""Initial revision — schema already applied via Prisma; stamp-only no-op."""

from alembic import op

revision = "0001_fastapi_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Tables already exist from the previous Prisma migrations.
    # This revision exists so Alembic can track future FastAPI-era changes.
    pass


def downgrade() -> None:
    pass
