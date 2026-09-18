"""empty

Revision ID: 8e4f6aa2d51e
Revises: 
Create Date: 2026-08-13 00:32:43.637424

"""
from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = '8e4f6aa2d51e'
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""


def downgrade() -> None:
    """Downgrade schema."""
