"""Review turns: a number per pass, recorded on the round and hidden in the published body.

A pull request can be reviewed several times — the initial pass, a watch delta, a re-run after the
rules changed. The number is ours: it is stored on the round and written to the comment only as an
invisible marker, never as text the PR author reads (phase 67 wrote a footer; phase 69 hides it).
"""

from __future__ import annotations

import json

from app.models.review import CodeReview
from app.services import apply_service, github_service
from tests.conftest import start_review
from tests.fixtures import accept_findings, provision
from tests.test_review_pipeline import FINDINGS, configure

PR_URL = "https://github.com/octo/example/pull/123"


def _seed(client, monkeypatch) -> dict:
    configure(monkeypatch, json.dumps(FINDINGS))
    provision(client)
    return start_review(client, PR_URL, "ollama-local:llama3")


def test_a_root_review_is_turn_one(client, monkeypatch):
    review = _seed(client, monkeypatch)

    assert review["turn_number"] == 1


def test_each_rerun_increments_the_turn(client, monkeypatch):
    review = _seed(client, monkeypatch)

    second = client.post(f"/api/reviews/{review['id']}/rerun", json={"audit_declines": False})
    assert second.status_code == 202, second.text
    third = client.post(f"/api/reviews/{second.json()['id']}/rerun", json={"audit_declines": False})
    assert third.status_code == 202, third.text

    assert client.get(f"/api/reviews/{second.json()['id']}").json()["turn_number"] == 2
    assert client.get(f"/api/reviews/{third.json()['id']}").json()["turn_number"] == 3


def test_the_turn_is_a_hidden_marker_and_never_visible_text():
    review = CodeReview(id=61, pr_url=PR_URL, vcs="github", status="draft", turn_number=2)

    marked = apply_service._with_turn("**Medium** — a finding.", review)

    assert marked.startswith("**Medium** — a finding.")
    assert marked.endswith("<!-- cr-turn:2 review:61 -->")
    # Nothing a reader of the pull request would see: no rule, no footer, no italic line.
    assert "---" not in marked
    assert "Review turn" not in marked
    # Re-applying must not stack a second marker.
    assert apply_service._with_turn(marked, review) == marked


def test_an_empty_body_is_not_marked():
    review = CodeReview(id=61, pr_url=PR_URL, vcs="github", status="draft", turn_number=1)

    assert apply_service._with_turn("   ", review) == ""


def test_a_published_finding_records_its_turn_on_the_round(client, monkeypatch):
    review = _seed(client, monkeypatch)
    accept_findings(client, review)
    calls: list[dict] = []

    async def fake_post(token, repo_full_name, number, payload, base_url=None):
        calls.append(payload)
        return {"html_url": "https://github.com/octo/example/pull/123#pullrequestreview-1"}

    monkeypatch.setattr(github_service, "post_review", fake_post)
    applied = client.post(f"/api/reviews/{review['id']}/apply", json={"event": "REQUEST_CHANGES"})

    assert applied.status_code == 200, applied.text
    bodies = [comment["body"] for comment in calls[0]["comments"]]
    assert bodies, "nothing was published"
    assert all("<!-- cr-turn:1 review:" in body for body in bodies)
    assert all("Review turn" not in body for body in bodies)

    detail = client.get(f"/api/reviews/{review['id']}").json()
    published = [
        round_row
        for thread in detail["threads"]
        for round_row in thread["rounds"]
        if round_row["status"] == "published"
    ]
    assert published, "no round was marked published"
    assert all(round_row["published_turn"] == 1 for round_row in published)
