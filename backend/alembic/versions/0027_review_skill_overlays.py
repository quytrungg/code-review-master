"""code_reviews.skill_overlays: which skill sets are layered over the review's foundation.

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-07

A foundation is a whole rule folder; picking one replaces the set. Phase 65 lets a review name its
base foundation plus any number of small *sets*, merged at prompt-build time. The list is a JSON array
of foundation ids — no foreign key, because a set that is deleted should degrade to "no extra rules"
rather than block a review from loading, and the loader already tolerates a missing id.

NULL means "base only", which is exactly the behaviour of every review created before this revision,
so there is nothing to backfill.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("code_reviews") as batch:
        batch.add_column(sa.Column("skill_overlays", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("code_reviews") as batch:
        batch.drop_column("skill_overlays")
