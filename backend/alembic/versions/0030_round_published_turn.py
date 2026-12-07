"""thread_rounds.published_turn: which review turn posted this comment.

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-07

Phase 67 published the turn as a visible footer on every comment. It is our bookkeeping, not something
the PR author asked to see, so phase 69 keeps it hidden: the column is the record we query, and the
hidden `cr-turn` marker stays in the body for the comment on the forge.

NULL means "not published yet, or published before this revision" — there is nothing honest to
back-fill from, so the rows stay empty rather than claiming turn 1.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("thread_rounds") as batch:
        batch.add_column(sa.Column("published_turn", sa.Integer(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("thread_rounds") as batch:
        batch.drop_column("published_turn")
