"""Bulk round decisions: one request decides many findings, and nothing silently disappears.

The batch reuses `decide_round` for every rule, so these tests pin what is *different* about it —
the skipped-with-a-reason contract, and the fact that accepting in bulk keeps the drafted wording
instead of spending a model call per finding.
"""

from __future__ import annotations

import json

import pytest

from app.services import apply_service
from tests.conftest import start_review
from tests.fixtures import provision
from tests.test_apply import stub_post
from tests.test_review_pipeline import FINDINGS, configure

PR_URL = "https://github.com/octo/example/pull/123"


def seed_review(client, monkeypatch, findings=None) -> dict:
    configure(monkeypatch, json.dumps(findings or FINDINGS))
    provision(client)
    return start_review(client, PR_URL, "ollama-local:llama3")


def round_ids(review) -> list[int]:
    return [thread["rounds"][0]["id"] for thread in review["threads"]]


def test_bulk_accept_decides_every_round_without_calling_the_summariser(client, monkeypatch):
    review = seed_review(client, monkeypatch)

    async def forbidden(*args, **kwargs):
        raise AssertionError("bulk accept must not run a model pass per finding")

    # `apply_service` holds its own reference, so patch it where it is used.
    monkeypatch.setattr(apply_service, "summarise_round", forbidden)

    ids = round_ids(review)
    response = client.post(
        f"/api/reviews/{review['id']}/rounds/bulk-decision",
        json={"decision": "accept", "round_ids": ids},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["accepted"] == ids
    assert body["skipped"] == []
    for thread in body["review"]["threads"]:
        first = thread["rounds"][0]
        assert first["status"] == "pending_apply"
        # The finding's own text is what will be posted, and it stays editable from the panel.
        assert first["final_summary"].strip()


def test_bulk_accept_then_apply_publishes_one_review_with_every_comment(client, monkeypatch):
    review = seed_review(client, monkeypatch)
    calls = stub_post(
        monkeypatch, [{"html_url": "https://github.com/octo/example/pull/123#pullrequestreview-1"}]
    )

    client.post(
        f"/api/reviews/{review['id']}/rounds/bulk-decision",
        json={"decision": "accept", "round_ids": round_ids(review)},
    )
    applied = client.post(f"/api/reviews/{review['id']}/apply", json={"event": "COMMENT"})

    assert applied.status_code == 200, applied.text
    assert len(calls) == 1  # one review, not one request per finding
    assert len(calls[0]["payload"]["comments"]) == len(review["threads"])
    assert applied.json()["comments_posted"] == len(review["threads"])


def test_a_round_already_on_github_is_skipped_with_the_single_endpoint_wording(client, monkeypatch):
    review = seed_review(client, monkeypatch)
    ids = round_ids(review)
    stub_post(monkeypatch, [{"html_url": "https://github.com/octo/example/pull/123#pullrequestreview-2"}])
    client.post(
        f"/api/reviews/{review['id']}/rounds/bulk-decision",
        json={"decision": "accept", "round_ids": ids},
    )
    client.post(f"/api/reviews/{review['id']}/apply", json={"event": "COMMENT"})

    again = client.post(
        f"/api/reviews/{review['id']}/rounds/bulk-decision",
        json={"decision": "accept", "round_ids": ids},
    )

    assert again.status_code == 200, again.text
    body = again.json()
    assert body["accepted"] == []
    assert [row["round_id"] for row in body["skipped"]] == ids
    assert "already on GitHub" in body["skipped"][0]["reason"]


def test_an_unknown_round_is_skipped_and_does_not_fail_the_batch(client, monkeypatch):
    review = seed_review(client, monkeypatch)
    ids = round_ids(review)

    response = client.post(
        f"/api/reviews/{review['id']}/rounds/bulk-decision",
        json={"decision": "accept", "round_ids": [ids[0], 999_999]},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["accepted"] == [ids[0]]
    assert body["skipped"] == [
        {"round_id": 999_999, "reason": "That round does not belong to this review."}
    ]


def test_duplicate_ids_are_decided_once(client, monkeypatch):
    review = seed_review(client, monkeypatch)
    first = round_ids(review)[0]

    response = client.post(
        f"/api/reviews/{review['id']}/rounds/bulk-decision",
        json={"decision": "accept", "round_ids": [first, first]},
    )

    assert response.status_code == 200, response.text
    assert response.json()["accepted"] == [first]


def test_bulk_push_back_withdraws_every_selected_finding(client, monkeypatch):
    review = seed_review(client, monkeypatch)
    ids = round_ids(review)

    response = client.post(
        f"/api/reviews/{review['id']}/rounds/bulk-decision",
        json={"decision": "push_back", "round_ids": ids},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["accepted"] == ids
    for thread in body["review"]["threads"]:
        assert thread["rounds"][0]["status"] == "resolved_no_reply"


def test_an_empty_selection_is_a_validation_error(client, monkeypatch):
    review = seed_review(client, monkeypatch)

    response = client.post(
        f"/api/reviews/{review['id']}/rounds/bulk-decision",
        json={"decision": "accept", "round_ids": []},
    )

    assert response.status_code == 422


def test_another_accounts_review_is_a_404(client, second_client, monkeypatch):
    review = seed_review(client, monkeypatch)

    response = second_client.post(
        f"/api/reviews/{review['id']}/rounds/bulk-decision",
        json={"decision": "accept", "round_ids": round_ids(review)},
    )

    assert response.status_code == 404


@pytest.mark.parametrize("decision", ["publish", "resolve", "sideways"])
def test_only_accept_and_push_back_are_bulk_decisions(client, monkeypatch, decision):
    """`publish`/`resolve` stay single-endpoint aliases; the batch takes the two real decisions."""
    review = seed_review(client, monkeypatch)

    response = client.post(
        f"/api/reviews/{review['id']}/rounds/bulk-decision",
        json={"decision": decision, "round_ids": round_ids(review)},
    )

    assert response.status_code == 422
