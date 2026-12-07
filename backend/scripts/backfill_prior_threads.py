"""Move already-imported comments into the prior-review category (phase 71).

New imports read the hidden `cr-turn` marker and file the comment as `PRIOR_REVIEW`. Comments imported
before that change kept the marker in their stored body but were filed as `GITHUB_EXISTING`, so a
re-run's page shows them as someone else's threads until a *new* import happens. This script fixes the
rows already in the database, without waiting for the next review.

It is idempotent: a thread that is already `PRIOR_REVIEW` is left alone, and running it twice changes
nothing.

    cd backend && source .venv/bin/activate
    python scripts/backfill_prior_threads.py --dry-run
    python scripts/backfill_prior_threads.py
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.db.session import SessionLocal  # noqa: E402
from app.models.review import ThreadMessage, ThreadOrigin  # noqa: E402

MARKER = re.compile(r"<!--\s*cr-turn:(\d+)\s+review:(\d+)\s*-->")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="report what would change, write nothing")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        messages = db.scalars(
            select(ThreadMessage).where(ThreadMessage.content.like("%cr-turn:%"))
        ).all()
        moved = 0
        for message in messages:
            match = MARKER.search(message.content or "")
            if not match:
                continue
            thread = message.thread
            if thread is None or thread.origin == ThreadOrigin.PRIOR_REVIEW:
                continue
            turn, review_id = int(match.group(1)), int(match.group(2))
            moved += 1
            print(
                f"thread {thread.id} (review {thread.review_id}) {thread.file_path}:{thread.line_number}"
                f" -> PRIOR_REVIEW · review {review_id} · turn {turn}"
            )
            if args.dry_run:
                continue
            thread.origin = ThreadOrigin.PRIOR_REVIEW
            thread.source_review_id = review_id
            thread.source_turn = turn
            # The marker is ours; the app should show the comment as a reader sees it.
            message.content = MARKER.sub("", message.content or "").strip() or "(empty comment)"
        if args.dry_run:
            print(f"{moved} thread(s) would move.")
        else:
            db.commit()
            print(f"{moved} thread(s) moved.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
