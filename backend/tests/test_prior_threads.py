"""Prior-review threads and declines that only exist on the pull request (phase 71).

A re-run imports the PR's comments. Some of them were written by this tool on an earlier turn — the
hidden `cr-turn` marker says so — and those must not be filed as this review's AI findings. Their
replies are also the best evidence of a decline the parent review never synced.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import cast

from app.models.review import (
    CodeReview,
    MessageRole,
    ReviewThread,
    RoundStatus,
    ThreadMessage,
    ThreadOrigin,
    ThreadRound,
    ThreadStatus,
)
from app.services import decline_audit_service, thread_sync
from app.services.thread_sync import InboundThread, new_existing_thread

MARKED = "**Medium** — the gate reads the derived flag.\n\n<!-- cr-turn:2 review:159 -->"


def _inbound(body: str, author: str = "duydoquoc", replies=()) -> InboundThread:
    return InboundThread(
        path="src/a.tsx",
        line_number=10,
        diff_hunk="@@",
        root_id=501,
        author=author,
        body=body,
        created_at=datetime.now(timezone.utc),
        replies=tuple(replies),
    )


def test_a_marked_comment_imports_as_a_prior_review_thread():
    thread = new_existing_thread(1, _inbound(MARKED))

    assert thread.origin == ThreadOrigin.PRIOR_REVIEW
    assert thread.source_review_id == 159
    assert thread.source_turn == 2
    # The marker is ours, not something the reader should see in the app.
    assert "cr-turn" not in thread.messages[0].content
    assert thread.messages[0].content.startswith("**Medium** — the gate reads")


def test_a_plain_comment_stays_a_github_thread():
    thread = new_existing_thread(1, _inbound("This is unbounded on large tenants.", author="author"))

    assert thread.origin == ThreadOrigin.GITHUB_EXISTING
    assert thread.source_review_id is None
    assert thread.source_turn is None


def test_provenance_without_a_marker_is_none():
    assert thread_sync._provenance("plain text") == (ThreadOrigin.GITHUB_EXISTING, None, None)
    assert thread_sync._provenance(None) == (ThreadOrigin.GITHUB_EXISTING, None, None)


def _published_thread(line: int = 10, root: int = 501) -> ReviewThread:
    thread = ReviewThread(
        file_path="src/a.tsx",
        line_number=line,
        github_root_comment_id=root,
        original_author="duydoquoc",
        thread_status=ThreadStatus.APPLIED,
        current_round=1,
    )
    thread.messages.append(
        ThreadMessage(role=MessageRole.ASSISTANT, content="**Medium** — the gate reads the flag.")
    )
    thread.rounds.append(ThreadRound(round_number=1, status=RoundStatus.PUBLISHED))
    return thread


def _imported_reply_thread(reply_author: str, reply: str) -> ReviewThread:
    thread = ReviewThread(
        file_path="src/a.tsx",
        line_number=10,
        github_root_comment_id=501,
        original_author="duydoquoc",
        thread_status=ThreadStatus.ACTIVE,
        current_round=1,
    )
    thread.messages.append(
        ThreadMessage(role=MessageRole.USER, content="the finding", is_external=True, author="duydoquoc")
    )
    thread.messages.append(
        ThreadMessage(role=MessageRole.USER, content=reply, is_external=True, author=reply_author)
    )
    return thread


def test_an_unanswered_author_reply_is_evidence_of_a_decline():
    class _Review:
        id = 161
        threads = [_imported_reply_thread("author", "Already handled at line 992.")]

    evidence = decline_audit_service.evidence_from_imports(cast(CodeReview, _Review()))

    assert evidence == {501: "Already handled at line 992."}


def test_our_own_reply_is_not_evidence_of_a_decline():
    class _Review:
        id = 161
        threads = [_imported_reply_thread("duydoquoc", "Thanks — fixed in 9f1c.")]

    assert decline_audit_service.evidence_from_imports(cast(CodeReview, _Review())) == {}


def test_a_published_finding_with_an_imported_decline_is_audited():
    source = _published_thread()
    review = _imported_reply_thread("author", "Already handled at line 992.")

    class _Parent:
        id = 159
        turn_number = 1
        threads = [source]

    class _Child:
        id = 161
        threads = [review]

    entries = decline_audit_service._entries(
        cast(CodeReview, _Parent()),
        cast(CodeReview, _Child()),
        {"src/a.tsx"},
        decline_audit_service.evidence_from_imports(cast(CodeReview, _Child())),
    )

    assert len(entries) == 1
    assert entries[0]["decline_evidence"] == "Already handled at line 992."
    assert entries[0]["source_turn"] == 1


def test_a_published_finding_without_a_reply_is_not_audited():
    class _Parent:
        id = 159
        turn_number = 1
        threads = [_published_thread()]

    class _Child:
        id = 161
        threads = []

    assert (
        decline_audit_service._entries(
            cast(CodeReview, _Parent()), cast(CodeReview, _Child()), {"src/a.tsx"}
        )
        == []
    )
