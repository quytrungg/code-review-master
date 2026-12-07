"""code_reviews.turn_number: which pass produced this review.

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-07

A pull request can be reviewed more than once — an initial review, a watch delta on a later push, a
re-run after the rules changed — and the published comments are otherwise indistinguishable. This
column numbers the pass: a root review is turn 1 and any review created from a parent is
`parent.turn_number + 1`.

Existing rows default to 1: the chain is only meaningful from here on, and their `parent_review_id`
still records it honestly. No backfill walks the chain, because a deleted middle review would make the
walk produce a number the operator never saw.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("code_reviews") as batch:
        batch.add_column(
            sa.Column("turn_number", sa.Integer(), nullable=False, server_default=sa.text("1"))
        )


def downgrade() -> None:
    with op.batch_alter_table("code_reviews") as batch:
        batch.drop_column("turn_number")
