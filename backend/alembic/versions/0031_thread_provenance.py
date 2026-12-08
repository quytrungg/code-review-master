"""review_threads.source_review_id / source_turn: where an imported comment came from.

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-07

A re-run imports the pull request's comments, and some of them were written by this tool on an earlier
turn. The published body carries a hidden `cr-turn` marker naming that review and turn; phase 71 reads
it so those threads can be filed as `PRIOR_REVIEW` instead of "someone else's thread" and the app can
say which pass raised them.

Existing rows stay NULL: we do not know which of them came from us, and guessing from text would be a
lie. The next import fills it in.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("review_threads") as batch:
        batch.add_column(sa.Column("source_review_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("source_turn", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("review_threads") as batch:
        batch.drop_column("source_turn")
        batch.drop_column("source_review_id")
