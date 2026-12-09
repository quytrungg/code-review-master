"""Learning from a day of published findings (phase 74).

The interesting part is not the model call — it is the evidence the call receives: today's findings,
each with the author's answer, split into accepted and declined, plus the rule that an edit may only be
applied when its text matches exactly once.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from types import SimpleNamespace
from typing import cast
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.review import (
    MessageRole,
    ReviewThread,
    RoundStatus,
    ThreadMessage,
    ThreadOrigin,
    ThreadRound,
    ThreadStatus,
)
from app.services import skills_service, today_learning_service


def _review(threads) -> SimpleNamespace:
    return SimpleNamespace(
        id=42, threads=threads, github_root_comment_id=None, original_author=None
    )


def _finding(line: int, text: str, *, applied: bool = True) -> ReviewThread:
    thread = ReviewThread(
        file_path="src/a.tsx",
        line_number=line,
        thread_status=ThreadStatus.APPLIED if applied else ThreadStatus.ACTIVE,
        origin=ThreadOrigin.AI_GENERATED,
        current_round=1,
    )
    thread.messages.append(ThreadMessage(role=MessageRole.ASSISTANT, content=text))
    thread.rounds.append(ThreadRound(round_number=1, status=RoundStatus.PUBLISHED))
    return thread


class _DB:
    """Enough of a session for `collect`: one `scalars(...).all()` of today's reviews."""

    def __init__(self, reviews):
        self._reviews = reviews

    def scalars(self, _statement):
        return SimpleNamespace(all=lambda: self._reviews)


def test_collect_splits_today_by_outcome():
    accepted = _finding(1, "**Medium** — the guard is missing.")
    declined = _finding(2, "**Low** — rename this variable.")
    declined.dropped = True
    draft = _finding(3, "**High** — not published yet.", applied=False)
    draft.rounds.clear()

    rows = today_learning_service.collect(
        cast(Session, _DB([_review([accepted, declined, draft])])), 1
    )

    assert [row["outcome"] for row in rows] == ["accepted", "declined"]
    assert {row["file_path"] for row in rows} == {"src/a.tsx"}


def test_collect_ignores_threads_that_are_not_ours():
    foreign = _finding(1, "someone else's comment")
    foreign.origin = ThreadOrigin.GITHUB_EXISTING

    assert today_learning_service.collect(cast(Session, _DB([_review([foreign])])), 1) == []


def test_the_prompt_groups_accepted_and_declined():
    rows = [
        {"review_id": 1, "file_path": "a.tsx", "line_number": 1, "finding": "keep me",
         "outcome": "accepted", "answer": "Accepted. Fixed."},
        {"review_id": 1, "file_path": "b.tsx", "line_number": 2, "finding": "drop me",
         "outcome": "declined", "answer": "Declined, out of scope."},
    ]

    prompt = today_learning_service.prompts.build_today_learning_prompt("2026-12-07", rows)

    assert "## Accepted (1)" in prompt
    assert "## Declined (1)" in prompt
    assert "Declined, out of scope." in prompt


def test_an_edit_that_does_not_match_is_refused():
    foundation = skills_service.create_foundation_from_files(
        f"learn-{uuid4().hex[:6]}", [("SKILL.md", b"# Base\n\nrule one\n")]
    )

    updates, warnings = today_learning_service._validated_edits(
        foundation.id,
        [{"file": "SKILL.md", "oldText": "text that is not there", "newText": "x"}],
    )

    assert updates == []
    assert warnings and "does not appear" in warnings[0]


def test_a_matching_edit_is_merged_into_the_file():
    foundation = skills_service.create_foundation_from_files(
        f"learn-{uuid4().hex[:6]}", [("SKILL.md", b"# Base\n\nrule one\n")]
    )

    updates, warnings = today_learning_service._validated_edits(
        foundation.id,
        [{"file": "SKILL.md", "oldText": "rule one", "newText": "rule one, sharpened"}],
    )

    assert warnings == []
    assert updates[0]["file"] == "SKILL.md"
    assert "sharpened" in updates[0]["content"]


def test_the_suggestion_file_names_the_day_and_the_counts(tmp_path, monkeypatch):
    monkeypatch.setattr(
        today_learning_service,
        "_suggestion_file",
        lambda day: tmp_path / f"eh-skill-hub-code-review-{day}.md",
    )

    learning = today_learning_service.TodayLearning(
        day="2026-12-07",
        reviewed=3,
        accepted=2,
        declined=1,
        lessons=[{"rule": "Check the derived guard first.", "evidence": "a declined finding"}],
    )
    target = today_learning_service._suggestion_file(learning.day)
    target.write_text(
        today_learning_service._suggestion_markdown(
            learning.day, "opencode:deepseek", learning, "## Rule\n\nRead the derived helper."
        ),
        encoding="utf-8",
    )

    body = target.read_text(encoding="utf-8")
    assert "2026-12-07" in body
    assert "2 accepted, 1 declined" in body
    assert "Read the derived helper." in body
    assert "Check the derived guard first." in body


def test_a_day_with_nothing_published_is_a_409(client, monkeypatch):
    from app.services import today_learning_service as service

    async def empty(_db, **_kwargs):
        raise service.LearningError("Nothing published today to learn from.", 409)

    monkeypatch.setattr(service, "learn", empty)
    response = client.post(
        "/api/skills/learn-today", json={"model": "ollama-local:llama3", "apply": False}
    )

    assert response.status_code == 409, response.text


def test_the_endpoint_returns_the_summary(client, monkeypatch):
    from app.services import today_learning_service as service

    async def fake(_db, **_kwargs):
        return service.TodayLearning(
            day="2026-12-07",
            reviewed=4,
            accepted=3,
            declined=1,
            lessons=[{"rule": "Read the derived guard.", "evidence": "a decline"}],
            edits=[{"file": "SKILL.md", "status": "applied"}],
            suggestion_path="docs/suggestions/eh-skill-hub-code-review-2026-12-07.md",
        )

    monkeypatch.setattr(service, "learn", fake)
    response = client.post(
        "/api/skills/learn-today", json={"model": "ollama-local:llama3", "apply": True}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["reviewed"] == 4
    assert body["declined"] == 1
    assert body["edits"][0]["status"] == "applied"
    assert body["suggestion_path"].startswith("docs/suggestions/")
