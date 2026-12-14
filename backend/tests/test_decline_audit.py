"""A re-run with a chosen model, and the audit of the declines it repeats (phase 66).

Two behaviours are pinned here: the model a re-run spends is the one asked for, and the audit covers
only findings that were actually declined — never a published one, never one whose file left the diff.
"""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace
from typing import cast

from sqlalchemy.orm import Session

from app.models.review import (
    CodeReview,
    MessageRole,
    ReviewThread,
    RoundStatus,
    ThreadMessage,
    ThreadRound,
    ThreadStatus,
)
from app.services import decline_audit_service, keys_service, llm_service, prompts, review_pipeline
from tests.conftest import start_review
from tests.fixtures import provision
from tests.test_review_pipeline import FINDINGS, configure

PR_URL = "https://github.com/octo/example/pull/123"


class _Source:
    """The only attribute the collector reads: `.threads`."""

    def __init__(self, threads):
        self.threads = threads


def _source(threads) -> CodeReview:
    """A stand-in for a review row: the collector reads nothing but `.threads`."""
    return cast(CodeReview, _Source(threads))


def _thread(path="src/a.tsx", line=10, *, dropped=False, status=ThreadStatus.ACTIVE, rounds=()):
    thread = ReviewThread(
        file_path=path,
        line_number=line,
        thread_status=status,
        dropped=dropped,
        current_round=1,
    )
    for round_status in rounds:
        thread.rounds.append(ThreadRound(round_number=1, status=round_status))
    return thread


def _round(number: int = 1, status: str = RoundStatus.DRAFTING, inbound: str | None = None):
    return ThreadRound(round_number=number, status=status, inbound_body=inbound)


def test_a_published_finding_nobody_answered_is_not_audited():
    accepted = _thread(status=ThreadStatus.APPLIED, rounds=(RoundStatus.PUBLISHED,))
    dropped = _thread(line=20, dropped=True)

    collected = decline_audit_service.declined_threads(_source([accepted, dropped]))

    assert [thread.line_number for thread in collected] == [20]


def test_a_published_finding_the_author_pushed_back_on_is_audited():
    """The case this feature exists for: we posted it, they declined it, we conceded."""
    thread = _thread(status=ThreadStatus.RESOLVED)
    thread.rounds.append(_round(1, RoundStatus.PUBLISHED))
    thread.rounds.append(_round(2, RoundStatus.RESOLVED_NO_REPLY, inbound="Already handled at 992."))

    collected = decline_audit_service.declined_threads(_source([thread]))

    assert [item.id for item in collected] == [thread.id]


def test_a_thread_we_are_still_arguing_is_not_a_decline():
    thread = _thread(status=ThreadStatus.APPLIED)
    thread.rounds.append(_round(1, RoundStatus.PUBLISHED))
    thread.rounds.append(_round(2, RoundStatus.PUBLISHED, inbound="Not a bug."))

    assert decline_audit_service.declined_threads(_source([thread])) == []


def test_dropped_and_closed_without_reply_are_audited():
    dropped = _thread(line=1, dropped=True)
    closed = _thread(line=2)
    closed.rounds.append(_round(1, RoundStatus.RESOLVED_NO_REPLY, inbound="By design."))
    resolved = _thread(line=3, status=ThreadStatus.RESOLVED)
    resolved.messages.append(ThreadMessage(role=MessageRole.USER, content="Out of scope."))
    still_open = _thread(line=4, status=ThreadStatus.ACTIVE, rounds=(RoundStatus.DRAFTING,))

    collected = decline_audit_service.declined_threads(
        _source([dropped, closed, resolved, still_open])
    )

    assert [thread.line_number for thread in collected] == [1, 2, 3]


def test_a_file_outside_the_new_diff_is_skipped_as_outdated():
    present = _thread(path="src/a.tsx", line=1, dropped=True)
    gone = _thread(path="src/removed.tsx", line=2, dropped=True)
    present.messages.append(
        ThreadMessage(role=MessageRole.ASSISTANT, content="Save can hang on a slow lookup.")
    )

    entries = decline_audit_service._entries(
        _source([present, gone]), _source([]), {"src/a.tsx"}
    )

    assert [entry["file_path"] for entry in entries] == ["src/a.tsx"]
    assert entries[0]["finding"] == "Save can hang on a slow lookup."


def test_the_decline_evidence_is_the_latest_inbound_reply():
    thread = _thread(dropped=True)
    thread.messages.append(ThreadMessage(role=MessageRole.ASSISTANT, content="A finding."))
    thread.messages.append(ThreadMessage(role=MessageRole.USER, content="Already handled at line 992."))
    thread.messages.append(ThreadMessage(role=MessageRole.USER, content="The derived flag covers it."))

    entries = decline_audit_service._entries(
        _source([thread]), _source([]), {thread.file_path}
    )

    assert entries[0]["decline_evidence"] == "The derived flag covers it."


def test_merge_maps_outcomes_and_downgrades_junk():
    entries = [
        {"thread_id": 1, "file_path": "a", "line_number": 1, "finding": "f"},
        {"thread_id": 2, "file_path": "a", "line_number": 2, "finding": "f"},
        {"thread_id": 3, "file_path": "a", "line_number": 3, "finding": "f"},
    ]
    document = {
        "assessments": [
            {"thread_id": 1, "outcome": "correct", "reason": "Already handled."},
            {"thread_id": 2, "outcome": "REOPEN", "reason": "Still present."},
            {"thread_id": 3, "outcome": "banana", "reason": "Hmm."},
        ]
    }

    rows = decline_audit_service._merge(entries, document)

    assert [row["outcome"] for row in rows] == ["correct", "reopen", "unclear"]


def test_merge_keeps_a_row_the_model_skipped():
    entries = [{"thread_id": 9, "file_path": "a", "line_number": 1, "finding": "f"}]

    rows = decline_audit_service._merge(entries, {"assessments": []})

    assert rows[0]["outcome"] == "unclear"
    assert "no assessment" in rows[0]["reason"]


def test_rerun_records_the_chosen_model_and_the_audit_flag(client, monkeypatch):
    configure(monkeypatch, json.dumps(FINDINGS))
    provision(client)
    source = start_review(client, PR_URL, "ollama-local:llama3")

    response = client.post(
        f"/api/reviews/{source['id']}/rerun",
        json={"model": "ollama-local:llama3", "audit_declines": True},
    )

    assert response.status_code == 202, response.text
    detail = client.get(f"/api/reviews/{response.json()['id']}").json()
    assert detail["model_used"] == "ollama-local:llama3"
    assert detail["audit_declines"] is True
    assert detail["decline_audit"] is None


def test_rerun_rejects_an_unknown_model(client, monkeypatch):
    configure(monkeypatch, json.dumps(FINDINGS))
    provision(client)
    source = start_review(client, PR_URL, "ollama-local:llama3")

    response = client.post(
        f"/api/reviews/{source['id']}/rerun", json={"model": "nope:nothing", "audit_declines": True}
    )

    assert response.status_code == 422, response.text
    assert "nope" in response.json()["detail"]


def test_an_audit_without_a_parent_does_nothing():
    import asyncio

    class _Row:
        parent_review_id = None

    stub_db = cast(Session, None)
    assert asyncio.run(decline_audit_service.audit(stub_db, cast(CodeReview, _Row()), files=[])) is None


def test_the_audit_result_lands_on_the_new_review(client, monkeypatch):
    configure(monkeypatch, json.dumps(FINDINGS))
    provision(client)
    source = start_review(client, PR_URL, "ollama-local:llama3")
    row = [
        {
            "thread_id": 1,
            "file_path": "src/a.tsx",
            "line_number": 10,
            "finding": "A finding.",
            "outcome": "reopen",
            "reason": "Still present at the new head.",
        }
    ]

    async def fake_audit(db, review, *, files):
        return json.dumps(row)

    monkeypatch.setattr(review_pipeline.decline_audit_service, "audit", fake_audit)
    response = client.post(
        f"/api/reviews/{source['id']}/rerun", json={"audit_declines": True}
    )

    assert response.status_code == 202, response.text
    detail = client.get(f"/api/reviews/{response.json()['id']}").json()
    assert detail["decline_audit"][0]["outcome"] == "reopen"


def test_entries_are_not_capped_at_one_prompt():
    """Phase 72: more declines than a batch are all collected, not truncated to 20."""
    threads = []
    for index in range(1, 26):
        thread = _thread(line=index, dropped=True)
        thread.id = index
        thread.messages.append(
            ThreadMessage(role=MessageRole.ASSISTANT, content=f"finding {index}")
        )
        threads.append(thread)

    entries = decline_audit_service._entries(_source(threads), _source([]), {"src/a.tsx"})

    assert len(entries) == 25


def test_the_audit_uses_one_call_per_batch_and_keeps_every_row(monkeypatch):
    from types import SimpleNamespace

    from app.services import keys_service, llm_service

    threads = []
    for index in range(1, 26):
        thread = _thread(line=index, dropped=True)
        thread.id = index
        thread.messages.append(
            ThreadMessage(role=MessageRole.ASSISTANT, content=f"finding {index}")
        )
        threads.append(thread)
    source = _source(threads)

    class _DB:
        def get(self, _model, _key):
            return source

    review = SimpleNamespace(
        id=9,
        parent_review_id=1,
        user_id=1,
        model_used="ollama-local:llama3",
        skill_foundation="code-review",
        threads=[],
        skill_overlays=None,
    )

    prompts_seen: list[str] = []

    async def fake_credentials(_db, _user_id, _provider):
        return object()

    async def fake_generate(_credentials, _model, _system, user_prompt, **_kwargs):
        prompts_seen.append(user_prompt)
        ids = [int(value) for value in __import__("re").findall(r"## thread (\d+)", user_prompt)]
        payload = {
            "assessments": [
                {"thread_id": thread_id, "outcome": "correct", "reason": "out of scope"}
                for thread_id in ids
            ]
        }
        return SimpleNamespace(text=json.dumps(payload))

    monkeypatch.setattr(keys_service, "credentials_for_provider", fake_credentials)
    monkeypatch.setattr(llm_service, "generate", fake_generate)

    files = [SimpleNamespace(path="src/a.tsx")]
    result = asyncio.run(decline_audit_service.audit(cast(Session, _DB()), cast(CodeReview, review), files=files))

    assert result is not None
    rows = json.loads(result)
    assert len(rows) == 25
    assert len(prompts_seen) == 2  # 20 + 5
    assert {row["outcome"] for row in rows} == {"correct"}


def test_the_audit_refreshes_the_threads_ingest_added(monkeypatch):
    """Phase 73: `review.threads` is stale during ingest unless the audit flushes and expires it."""
    from types import SimpleNamespace

    from app.services import keys_service, llm_service

    published = _thread(line=5, status=ThreadStatus.APPLIED)
    published.id = 1
    published.github_root_comment_id = 501
    published.messages.append(ThreadMessage(role=MessageRole.ASSISTANT, content="a finding"))
    published.rounds.append(_round(1, RoundStatus.PUBLISHED))
    source = _source([published])

    imported = _thread(line=5)
    imported.github_root_comment_id = 501
    imported.original_author = "duydoquoc"
    imported.messages.append(
        ThreadMessage(role=MessageRole.USER, content="a finding", is_external=True, author="duydoquoc")
    )
    imported.messages.append(
        ThreadMessage(
            role=MessageRole.USER,
            content="Declined. Covered by the spec.",
            is_external=True,
            author="author",
        )
    )

    class _DB:
        """A session whose relationship is stale until `expire` re-reads it."""

        def get(self, _model, _key):
            return source

        def flush(self):
            return None

        def expire(self, obj, _names):
            obj.threads = [imported]

    review = SimpleNamespace(
        id=9,
        parent_review_id=1,
        user_id=1,
        model_used="ollama-local:llama3",
        skill_foundation="code-review",
        threads=[],
        skill_overlays=None,
    )

    async def fake_credentials(_db, _user_id, _provider):
        return object()

    async def fake_generate(_credentials, _model, _system, user_prompt, **_kwargs):
        ids = [int(value) for value in __import__("re").findall(r"## thread (\d+)", user_prompt)]
        payload = {
            "assessments": [
                {"thread_id": thread_id, "outcome": "correct", "reason": "covered by spec"}
                for thread_id in ids
            ]
        }
        return SimpleNamespace(text=json.dumps(payload))

    monkeypatch.setattr(keys_service, "credentials_for_provider", fake_credentials)
    monkeypatch.setattr(llm_service, "generate", fake_generate)

    files = [SimpleNamespace(path="src/a.tsx")]
    result = asyncio.run(
        decline_audit_service.audit(cast(Session, _DB()), cast(CodeReview, review), files=files)
    )

    assert result is not None
    rows = json.loads(result)
    assert rows[0]["decline_evidence"] == "Declined. Covered by the spec."


def test_a_prose_answer_skips_the_batch_instead_of_failing_the_review(monkeypatch):
    """Claude has no `json_mode`; a prose reply used to escape the batch guard and leave the review
    `running` forever (phase 81)."""
    entries = [
        {
            "thread_id": 7,
            "file_path": "src/a.tsx",
            "line_number": 4,
            "finding": "**Medium.** the observer re-triggers itself",
            "decline_evidence": "Declined. The observer disconnects first.",
            "source_turn": None,
        }
    ]

    async def fake_credentials(_db, _user_id, _provider):
        return object()

    async def fake_generate(_credentials, _model, _system, _user_prompt, **_kwargs):
        return SimpleNamespace(text="I'm not able to make a verdict here, because I wasn't given the code.")

    monkeypatch.setattr(keys_service, "credentials_for_provider", fake_credentials)
    monkeypatch.setattr(llm_service, "generate", fake_generate)

    class _Snap:
        def flush(self):
            return None

        def expire(self, obj, _names):
            return None

    review = SimpleNamespace(
        id=9,
        parent_review_id=1,
        user_id=1,
        model_used="ollama-local:llama3",
        skill_foundation="code-review",
        threads=[],
        skill_overlays=None,
    )
    source = SimpleNamespace(id=1, threads=[])
    for entry in entries:
        entry["thread_id"] = 7
    monkeypatch.setattr(
        decline_audit_service,
        "_entries",
        lambda *args, **kwargs: [dict(entry) for entry in entries],
    )

    class _DB2:
        def get(self, _model, _id):
            return source

        def flush(self):
            return None

    result = asyncio.run(
        decline_audit_service.audit(
            cast(Session, _DB2()), cast(CodeReview, review), files=[SimpleNamespace(path="src/a.tsx")]
        )
    )

    assert result is None, "an unparsable answer records nothing and does not raise"


def test_the_audit_prompt_carries_the_code_and_its_own_contract():
    entries = [
        {
            "thread_id": 7,
            "file_path": "src/a.tsx",
            "line_number": 4,
            "finding": "**Medium.** the observer re-triggers itself",
            "decline_evidence": "Declined. The observer disconnects first.",
        }
    ]
    prompt = prompts.build_decline_audit_prompt(entries, {"src/a.tsx": "  40| + observer.disconnect()"})

    assert "## src/a.tsx" in prompt
    assert "40| + observer.disconnect()" in prompt
    assert "Return ONLY this JSON object" in prompt
    # Its own role, not the discussion contract.
    system = prompts.build_audit_system_prompt("# Review standards\n\nrule one")
    assert "re-checking findings this reviewer raised" in system
    assert "discussing a code review finding with a colleague" not in system
