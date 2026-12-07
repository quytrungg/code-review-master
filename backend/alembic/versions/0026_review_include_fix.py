"""code_reviews.include_fix: does a review propose fixes, or only name the problem?

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-06

Every finding ends with a concrete fix because that is what the ingest contract asks for. Some
reviews should not: the reviewer wants the observation without a prescription. The flag is stored on
the review because it changes how both comment-writing paths prompt the model — ingest and the round
summariser.

The server default backfills every existing row to `true`, which is exactly today's behaviour, so the
upgrade changes no output and no backfill script is needed.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("code_reviews") as batch:
        batch.add_column(
            sa.Column("include_fix", sa.Boolean(), nullable=False, server_default=sa.text("true"))
        )


def downgrade() -> None:
    with op.batch_alter_table("code_reviews") as batch:
        batch.drop_column("include_fix")
