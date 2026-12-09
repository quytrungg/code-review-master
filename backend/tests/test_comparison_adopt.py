"""Adopting a comparison run's findings into the primary review (phase 75).

The comparison review never publishes. What the operator can do is take a finding the second model found
and put it *in* the primary review, pre-accepted, so one Apply publishes both runs' work.
"""

from __future__ import annotations

from sqlalchemy import select, text

from app.db.session import SessionLocal
from app.models.review import (
    CodeReview,
    MessageRole,
    ReviewStatus,
    ReviewThread,
    RoundStatus,
    ThreadMessage,
    ThreadRound,
)
from app.services.finding_search import normalise
from tests.conftest import TEST_EMAIL
from tests.fixtures import PR_URL, provision

SHARED = "**High** — unbounded query; paginate it."
UNIQUE = "**Medium** — the cache key ignores the tenant."


def _user_id() -> int:
    with SessionLocal() as db:
        return db.execute(
            text("SELECT id FROM users WHERE email = :email"), {"email": TEST_EMAIL}
        ).scalar_one()


def _review(*, trigger: str | None = None, parent: int | None = None, status: str = ReviewStatus.DRAFT) -> int:
    with SessionLocal() as db:
        review = CodeReview(
            user_id=_user_id(),
            pr_url=PR_URL,
            vcs="github",
            pr_title="Harden query limits",
            pr_number=123,
            repo_full_name="octo/example",
            commit_id="abc123sha",
            model_used="ollama-local:llama3",
            skill_foundation="code-review",
            status=status,
            trigger=trigger,
            parent_review_id=parent,
        )
        db.add(review)
        db.commit()
        db.refresh(review)
        return review.id


def _thread(review_id: int, text: str, line: int = 11) -> int:
    with SessionLocal() as db:
        thread = ReviewThread(
            review_id=review_id,
            file_path="src/services/auth.py",
            line_number=line,
            diff_hunk="@@ -10,4 +10,5 @@\n+code",
            origin="AI_GENERATED",
            norm_key=normalise(text),
        )
        thread.messages.append(
            ThreadMessage(role=MessageRole.ASSISTANT, content=text, round_number=1)
        )
        thread.rounds.append(ThreadRound(round_number=1, status=RoundStatus.DRAFTING))
        db.add(thread)
        db.commit()
        db.refresh(thread)
        return thread.id


def _comparison_pair() -> tuple[int, int, int, int]:
    """`(primary_id, comparison_id, shared_primary_thread, unique_comparison_thread)`."""
    primary = _review()
    shared = _thread(primary, SHARED)
    comparison = _review(trigger="comparison", parent=primary)
    _thread(comparison, SHARED)  # both models found it
    unique = _thread(comparison, UNIQUE, line=42)
    return primary, comparison, shared, unique


def test_a_comparison_finding_is_copied_into_the_primary_pre_accepted(client):
    provision(client)
    primary, comparison, _shared, unique = _comparison_pair()

    response = client.post(
        f"/api/reviews/{comparison}/comparison/adopt", json={"thread_ids": [unique]}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["primary_review_id"] == primary
    assert len(body["created"]) == 1

    with SessionLocal() as db:
        copied = db.get(ReviewThread, body["created"][0])
        assert copied is not None
        assert copied.review_id == primary
        assert copied.source_review_id == comparison
        assert copied.line_number == 42
        assert copied.rounds[0].status == RoundStatus.PENDING_APPLY
        assert copied.rounds[0].final_summary == UNIQUE
        assert copied.messages[0].content == UNIQUE


def test_a_finding_the_primary_already_has_is_not_doubled(client):
    provision(client)
    primary, comparison, _shared, unique = _comparison_pair()
    duplicate = next(
        thread.id
        for thread in _threads(comparison)
        if thread.norm_key == normalise(SHARED)
    )

    response = client.post(
        f"/api/reviews/{comparison}/comparison/adopt", json={"thread_ids": [duplicate, unique]}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["created"]) == 1
    assert body["skipped"][0]["thread_id"] == duplicate
    assert "already has this finding" in body["skipped"][0]["reason"]


def test_adopting_from_the_primary_side_still_lands_in_the_primary(client):
    provision(client)
    primary, _comparison_id, _shared, unique = _comparison_pair()

    response = client.post(
        f"/api/reviews/{primary}/comparison/adopt", json={"thread_ids": [unique]}
    )

    assert response.status_code == 200, response.text
    assert response.json()["primary_review_id"] == primary


def test_a_review_without_a_comparison_is_a_404(client):
    provision(client)
    lone = _review()

    response = client.post(f"/api/reviews/{lone}/comparison/adopt", json={"thread_ids": [1]})

    assert response.status_code == 404, response.text


def test_a_running_primary_refuses_the_adoption(client):
    provision(client)
    primary = _review(status=ReviewStatus.RUNNING)
    comparison = _review(trigger="comparison", parent=primary)
    unique = _thread(comparison, UNIQUE)

    response = client.post(
        f"/api/reviews/{comparison}/comparison/adopt", json={"thread_ids": [unique]}
    )

    assert response.status_code == 409, response.text


def _threads(review_id: int) -> list[ReviewThread]:
    with SessionLocal() as db:
        return list(
            db.scalars(select(ReviewThread).where(ReviewThread.review_id == review_id)).all()
        )
