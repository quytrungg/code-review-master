"""Review turns: one number per pass, stamped on every published body (phase 67).

A pull request can be reviewed several times — the initial pass, a watch delta, a re-run after the
rules changed — and without this the comments are indistinguishable in the app and on GitHub.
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


def test_the_footer_names_the_turn_and_is_idempotent():
    review = CodeReview(id=61, pr_url=PR_URL, vcs="github", status="draft", turn_number=2)

    marked = apply_service._with_turn("**Medium** — a finding.", review)

    assert marked.endswith("<!-- cr-turn:2 review:61 -->")
    assert "_Review turn 2_" in marked
    assert marked.startswith("**Medium** — a finding.")
    # Re-applying must not stack a second footer.
    assert apply_service._with_turn(marked, review) == marked


def test_a_later_round_is_named_in_the_footer():
    review = CodeReview(id=61, pr_url=PR_URL, vcs="github", status="draft", turn_number=2)

    marked = apply_service._with_turn("Reply text.", review, round_number=3)

    assert "_Review turn 2 · round 3_" in marked


def test_an_empty_body_is_not_marked():
    review = CodeReview(id=61, pr_url=PR_URL, vcs="github", status="draft", turn_number=1)

    assert apply_service._with_turn("   ", review) == ""


def test_the_published_inline_body_carries_the_turn(client, monkeypatch):
    review = _seed(client, monkeypatch)
    accept_findings(client, review)
    calls: list[dict] = []

    async def fake_post(token, repo_full_name, number, payload, base_url=None):
        calls.append(payload)
        return {"html_url": "https://github.com/octo/example/pull/123#pullrequestreview-1"}

    monkeypatch.setattr(github_service, "post_review", fake_post)
    response = client.post(f"/api/reviews/{review['id']}/apply", json={"event": "REQUEST_CHANGES"})

    assert response.status_code == 200, response.text
    bodies = [comment["body"] for comment in calls[0]["comments"]]
    assert bodies, "nothing was published"
    assert all("<!-- cr-turn:1 review:" in body for body in bodies)
    assert all("_Review turn 1_" in body for body in bodies)
