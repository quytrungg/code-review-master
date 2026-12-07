"""Re-running a review: a new row that points back, never a rewrite of the first one."""

from __future__ import annotations

import json

from app.db.session import SessionLocal
from app.models.review import CodeReview, ReviewStatus
from app.models.watch import ReviewTrigger
from tests.conftest import start_review, wait_for_review
from tests.fixtures import provision
from tests.test_review_pipeline import FINDINGS, configure

PR_URL = "https://github.com/octo/example/pull/123"


def seed_review(client, monkeypatch) -> dict:
    configure(monkeypatch, json.dumps(FINDINGS))
    provision(client)
    return start_review(client, PR_URL, "ollama-local:llama3")


def _insert_review(client, **overrides) -> int:
    """A row straight in the database, for the states the API cannot put itself in on demand."""
    user = client.get("/api/auth/me").json()
    row = CodeReview(
        user_id=user["id"],
        pr_url=PR_URL,
        vcs="github",
        model_used=overrides.pop("model_used", "ollama-local:llama3"),
        skill_foundation=overrides.pop("skill_foundation", "code-review"),
        status=overrides.pop("status", ReviewStatus.RUNNING),
        **overrides,
    )
    db = SessionLocal()
    try:
        db.add(row)
        db.commit()
        db.refresh(row)
        return row.id
    finally:
        db.close()


def test_rerun_creates_a_second_review_linked_to_the_first(client, monkeypatch):
    source = seed_review(client, monkeypatch)

    response = client.post(f"/api/reviews/{source['id']}/rerun")

    assert response.status_code == 202, response.text
    body = response.json()
    assert body["id"] != source["id"]
    assert body["skill_foundation"] == source["skill_foundation"]

    created = wait_for_review(client, body["id"])
    assert created["parent_review_id"] == source["id"]
    # Same PR, same model, same foundation — a re-run of the same question, not a new one.
    assert created["pr_url"] == source["pr_url"]
    assert created["model_used"] == source["model_used"]
    assert created["skill_foundation"] == source["skill_foundation"]
    assert created["trigger"] is None

    # The source is untouched: still its own status and its own threads.
    original = client.get(f"/api/reviews/{source['id']}").json()
    assert original["status"] == source["status"]
    assert original["parent_review_id"] is None
    assert len(original["threads"]) == len(source["threads"])


def test_rerunning_a_rerun_extends_the_chain(client, monkeypatch):
    source = seed_review(client, monkeypatch)
    first = client.post(f"/api/reviews/{source['id']}/rerun").json()["id"]
    wait_for_review(client, first)

    second = client.post(f"/api/reviews/{first}/rerun")

    assert second.status_code == 202, second.text
    created = wait_for_review(client, second.json()["id"])
    assert created["parent_review_id"] == first


def test_a_running_review_cannot_be_rerun(client, monkeypatch):
    seed_review(client, monkeypatch)
    running = _insert_review(client, status=ReviewStatus.RUNNING)

    response = client.post(f"/api/reviews/{running}/rerun")

    assert response.status_code == 409
    assert "still running" in response.json()["detail"]


def test_one_running_review_per_pull_request(client, monkeypatch):
    seed_review(client, monkeypatch)
    finished = _insert_review(client, status=ReviewStatus.DRAFT)
    _insert_review(client, status=ReviewStatus.RUNNING)

    response = client.post(f"/api/reviews/{finished}/rerun")

    assert response.status_code == 409
    assert "already running" in response.json()["detail"]


def test_a_comparison_review_is_read_only(client, monkeypatch):
    seed_review(client, monkeypatch)
    comparison = _insert_review(
        client, status=ReviewStatus.DRAFT, trigger=ReviewTrigger.COMPARISON
    )

    response = client.post(f"/api/reviews/{comparison}/rerun")

    assert response.status_code == 409
    assert "comparison" in response.json()["detail"].lower()


def test_a_review_without_a_recorded_model_is_refused(client, monkeypatch):
    seed_review(client, monkeypatch)
    legacy = _insert_review(client, status=ReviewStatus.DRAFT, model_used=None)

    response = client.post(f"/api/reviews/{legacy}/rerun")

    assert response.status_code == 422
    assert "no model recorded" in response.json()["detail"]


def test_another_accounts_review_is_a_404(client, second_client, monkeypatch):
    source = seed_review(client, monkeypatch)

    response = second_client.post(f"/api/reviews/{source['id']}/rerun")

    assert response.status_code == 404


def test_an_unknown_review_is_a_404(client, monkeypatch):
    seed_review(client, monkeypatch)

    response = client.post("/api/reviews/999999/rerun")

    assert response.status_code == 404
