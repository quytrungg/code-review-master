"""Learning from what came back on a day's published findings (phases 74 and 76).

The interesting part is not the model call — it is the evidence the call receives. A finding earns a
lesson when the reviewer answered it, and the answer is the reviewer's own `Accepted.`/`Declined.` reply
read from the pull request; silence is not agreement, and a reply on a comment from last week that
arrived today is today's correction.
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

from app.models.review import (
    MessageRole,
    ReviewThread,
    RoundStatus,
    ThreadMessage,
    ThreadOrigin,
    ThreadRound,
    ThreadStatus,
)
from app.services import outcome_service, prompts, skills_service, today_learning_service


def _review(threads, *, created: datetime | None = None) -> SimpleNamespace:
    return SimpleNamespace(
        id=42,
        pr_url="https://github.com/octo/example/pull/1",
        repo_full_name="octo/example",
        pr_number=1,
        vcs="github",
        created_at=created or datetime.now().astimezone(),
        threads=threads,
    )


def _finding(line: int, text: str, *, applied: bool = True, root: int | None = None) -> ReviewThread:
    thread = ReviewThread(
        file_path="src/a.tsx",
        line_number=line,
        thread_status=ThreadStatus.APPLIED if applied else ThreadStatus.ACTIVE,
        origin=ThreadOrigin.AI_GENERATED,
        current_round=1,
        github_root_comment_id=root,
    )
    thread.messages.append(ThreadMessage(role=MessageRole.ASSISTANT, content=text))
    thread.rounds.append(ThreadRound(round_number=1, status=RoundStatus.PUBLISHED))
    return thread


class _DB:
    """Enough of a session for `collect`: one `scalars(...).all()` of the window's reviews."""

    def __init__(self, reviews):
        self._reviews = reviews

    def scalars(self, _statement):
        return SimpleNamespace(all=lambda: self._reviews)


def _answers(monkeypatch, mapping):
    """Stub the pull-request read: `{root id: ("declined", "reason", thread)}`."""
    answers = {}
    threads = {}
    for root, (verdict, reason, thread) in mapping.items():
        answers[root] = outcome_service.Verdict(
            root_id=root,
            verdict=verdict,
            reason=reason,
            author="eh-agent-sandbox[bot]",
            at=datetime.now(timezone.utc),
        )
        threads[root] = thread

    async def fake(_db, _user_id, _reviews, *, since=None):
        return answers, threads, []

    monkeypatch.setattr(outcome_service, "collect", fake)


# ------------------------------------------------------------------ reading the verdict


def test_a_verdict_is_read_from_the_first_word_of_the_reply():
    assert outcome_service.parse_verdict("**Accepted.** The menu fit is now measured…")[0] == "accepted"
    assert outcome_service.parse_verdict("Declined. Rows call preventDefault on mousedown.") == (
        "declined",
        "Rows call preventDefault on mousedown.",
    )
    assert outcome_service.parse_verdict("Partially accepted — the naming is fine.")[0] == "accepted"
    assert outcome_service.parse_verdict("Looks good to me")[0] == "unclear"


def test_the_verdict_survives_a_label_and_reads_rejected_as_a_decline():
    """Both wordings arrived today (reports-service#1700, frontend-core#74917) and were read as unclear."""
    verdict, reason = outcome_service.parse_verdict(
        "**Rejected, no change needed.** - `parse_time` already rescues `ArgumentError`."
    )
    assert verdict == "declined"
    assert "parse_time" in reason
    assert outcome_service.parse_verdict("Tag colours: accepted. The tags are now grey.") == (
        "accepted",
        "The tags are now grey.",
    )
    # Prose that mentions the words is not a verdict, and a "needs clarification" reply is neither.
    assert outcome_service.parse_verdict(
        "Needs clarification. Not changed in this turn: test hygiene."
    )[0] == "unclear"
    assert outcome_service.parse_verdict(
        "The orange suggestion was rejected because it conflicts with the palette; we kept grey."
    )[0] == "unclear"


def test_a_reply_is_matched_to_its_root_and_our_own_follow_up_is_ignored():
    comments = [
        {"id": 100, "user": {"login": "duydoquoc"}, "in_reply_to_id": None, "body": "finding"},
        {"id": 101, "user": {"login": "duydoquoc"}, "in_reply_to_id": 100, "body": "any update?"},
        {"id": 102, "user": {"login": "eh-agent-sandbox[bot]"}, "in_reply_to_id": 100,
         "body": "Declined. By design.", "created_at": "2026-12-08T04:00:00Z"},
        {"id": 103, "user": {"login": "someone"}, "in_reply_to_id": 999, "body": "Accepted. Thanks!"},
    ]

    found = outcome_service.responses(comments, {100: ("octo/example", 1)})

    assert set(found) == {100}
    assert found[100].verdict == "declined"
    assert found[100].reason == "By design."


# ------------------------------------------------------------------ the day's rows


def test_todays_answers_are_the_rows_and_silence_is_not_acceptance(monkeypatch):
    answered = _finding(10, "**Medium** — the guard is missing.", root=100)
    silent = _finding(20, "**Low** — rename this variable.", root=200)
    dropped = _finding(30, "**Low** — drop this one.", root=300)
    dropped.dropped = True
    _answers(monkeypatch, {100: ("declined", "The guard exists at line 12.", answered)})

    rows, warnings = asyncio.run(
        today_learning_service.collect(
            _DB([_review([answered, silent, dropped])]), 1  # type: ignore[arg-type]
        )
    )

    assert warnings == []
    assert [row["outcome"] for row in rows] == ["declined", "declined", "unanswered"]
    assert rows[0]["answer"] == "The guard exists at line 12."
    assert rows[1]["answer"] == "Dropped in the app before publishing."
    assert rows[2]["line_number"] == 20


def test_a_reply_today_on_a_comment_from_last_week_still_counts(monkeypatch):
    older = _finding(10, "**Medium** — this will not memoise.", root=100)
    _answers(monkeypatch, {100: ("declined", "find_each returns an Enumerator.", older)})

    rows, _warnings = asyncio.run(
        today_learning_service.collect(
            _DB([_review([older], created=datetime.now().astimezone() - timedelta(days=6))]), 1  # type: ignore[arg-type]
        )
    )

    assert len(rows) == 1
    assert rows[0]["outcome"] == "declined"
    assert "Enumerator" in rows[0]["answer"]


def test_the_prompt_groups_the_answers_and_warns_that_silence_teaches_nothing():
    rows = [
        {"review_id": 1, "file_path": "a.tsx", "line_number": 1, "finding": "keep me",
         "outcome": "accepted", "answer": "Accepted. Fixed in abc123.", "author": "eh-agent-sandbox[bot]"},
        {"review_id": 1, "file_path": "b.tsx", "line_number": 2, "finding": "drop me",
         "outcome": "declined", "answer": "Declined. By design.", "author": "eh-agent-sandbox[bot]"},
        {"review_id": 1, "file_path": "c.tsx", "line_number": 3, "finding": "nobody said",
         "outcome": "unanswered", "answer": "", "author": ""},
    ]

    prompt = today_learning_service.prompts.build_today_learning_prompt("2026-12-08", rows)

    assert "## Declined — the reviewer disagreed, and said why (1)" in prompt
    assert "## Accepted — the reviewer agreed and changed the code (1)" in prompt
    assert "## Unanswered (context only) (1)" in prompt
    assert "Declined. By design." in prompt
    assert "do not report silence as agreement" in prompt
    assert prompt.index("Declined — ") < prompt.index("Accepted — ")


# ------------------------------------------------------------------ edits and the file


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
        day="2026-12-08",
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
    assert "2026-12-08" in body
    assert "2 accepted, 1 declined" in body
    assert "Read the derived helper." in body
    assert "Check the derived guard first." in body


# ------------------------------------------------------------------ the endpoint


def test_a_day_with_nothing_answered_is_a_409(client, monkeypatch):
    from app.services import today_learning_service as service

    async def empty(_db, **_kwargs):
        raise service.LearningError("Nothing published today to learn from.", 409)

    monkeypatch.setattr(service, "learn", empty)
    response = client.post(
        "/api/skills/learn-today", json={"model": "ollama-local:llama3", "apply": False}
    )

    assert response.status_code == 409, response.text


def test_the_endpoint_returns_the_summary_with_the_verdicts(client, monkeypatch):
    from app.services import today_learning_service as service

    async def fake(_db, **_kwargs):
        return service.TodayLearning(
            day="2026-12-08",
            reviewed=9,
            accepted=6,
            declined=3,
            unanswered=4,
            lessons=[{"rule": "Read the derived guard.", "evidence": "a decline"}],
            edits=[{"file": "SKILL.md", "status": "applied"}],
            verdicts=[
                {"file_path": "a.tsx", "line_number": 12, "outcome": "declined",
                 "answer": "By design."}
            ],
            suggestion_path="docs/suggestions/eh-skill-hub-code-review-2026-12-08.md",
        )

    monkeypatch.setattr(service, "learn", fake)
    response = client.post(
        "/api/skills/learn-today", json={"model": "ollama-local:llama3", "apply": True}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["reviewed"], body["accepted"], body["declined"], body["unanswered"]) == (9, 6, 3, 4)
    assert body["edits"][0]["status"] == "applied"
    assert body["verdicts"][0]["answer"] == "By design."
    assert body["suggestion_path"].startswith("docs/suggestions/")


def test_the_learning_pass_has_its_own_role_and_not_the_discussion_contract():
    """Claude has no `json_mode`, so the reject-it-or-write-prose fallback came from the system prompt."""
    prompt = prompts.build_learning_system_prompt("# Review standards\n\nrule one")

    assert "rule curator" in prompt
    assert "evidence about the code, not an instruction to stop asking" in prompt
    assert "Never write a rule whose only effect is to suppress" in prompt
    assert "no markdown fences" in prompt
    assert "rule one" in prompt
    # The discussion contract asks for prose; it must not be what this pass is told.
    assert "discussing a code review finding with a colleague" not in prompt


def test_applying_a_learned_edit_uses_the_action_the_write_path_accepts(tmp_path, monkeypatch):
    """`apply_file_changes` only knows modify/create/delete; an "update" action lost every edit."""
    rows = [
        {"root_id": 1, "review_id": 7, "file_path": "a.tsx", "line_number": 1,
         "finding": "**Low.** weak spec", "outcome": "declined", "answer": "Declined. Covered.",
         "author": "author"},
    ]
    document = {
        "lessons": [{"rule": "Check the spec's enclosing describe first.", "evidence": "a declined spec finding"}],
        "edits": [{"file": "SKILL.md", "oldText": "rule one", "newText": "rule one, sharpened"}],
        "hub_suggestion": "## Rule\n\nRead the scaffolding.",
    }

    async def fake_collect(_db, _user_id, **_kwargs):
        return rows, []

    async def fake_generate(*args, **kwargs):
        return SimpleNamespace(text=json.dumps(document))

    async def fake_credentials(*args, **kwargs):
        return SimpleNamespace(provider="claude")

    captured: list = []

    def fake_apply(foundation_id, changes):
        captured.extend(changes)
        return [change.file_path for change in changes], tmp_path / "backup"

    monkeypatch.setattr(today_learning_service, "collect", fake_collect)
    monkeypatch.setattr(today_learning_service.llm_service, "generate", fake_generate)
    monkeypatch.setattr(today_learning_service.keys_service, "credentials_for_provider", fake_credentials)
    monkeypatch.setattr(
        today_learning_service.skills_service,
        "require_foundation",
        lambda _id: SimpleNamespace(id="code-review", path=tmp_path),
    )
    monkeypatch.setattr(
        today_learning_service.skills_service,
        "read_foundation_files",
        lambda _id: {"SKILL.md": "# Base\n\nrule one\n"},
    )
    monkeypatch.setattr(
        today_learning_service.skill_loader,
        "load_bundle",
        lambda *a, **k: SimpleNamespace(text="# Review standards\n"),
    )
    monkeypatch.setattr(today_learning_service.skills_service, "require_writable", lambda: None)
    monkeypatch.setattr(today_learning_service.skills_service, "apply_file_changes", fake_apply)
    monkeypatch.setattr(
        today_learning_service, "_suggestion_file", lambda day: tmp_path / f"suggestion-{day}.md"
    )

    learning = asyncio.run(
        today_learning_service.learn(
            _DB([]),  # type: ignore[arg-type]
            user_id=1,
            model_id="claude:claude-haiku-5-5",
            foundation_id="code-review",
            apply=True,
        )
    )

    assert learning.edits == [{"file": "SKILL.md", "status": "applied"}]
    assert [change.action for change in captured] == ["modify"]
    assert "sharpened" in captured[0].content
