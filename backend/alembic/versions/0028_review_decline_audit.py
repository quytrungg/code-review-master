"""code_reviews.audit_declines / decline_audit: re-check the previous review's declined findings.

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-07

A re-run is a new review that points back at the one it repeats (`parent_review_id`, phase 63). Phase
66 adds two columns so that re-run can also answer "were those declines right?": a flag recording
that the reviewer asked for the audit, and the result as JSON.

`decline_audit` is nullable: an audit that was never requested, found nothing to check, or could not
be produced is honestly "no audit" rather than an empty array that looks like "nothing declined".
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("code_reviews") as batch:
        batch.add_column(
            sa.Column("audit_declines", sa.Boolean(), nullable=False, server_default=sa.text("false"))
        )
        batch.add_column(sa.Column("decline_audit", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("code_reviews") as batch:
        batch.drop_column("decline_audit")
        batch.drop_column("audit_declines")
