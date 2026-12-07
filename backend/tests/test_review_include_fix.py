"""A review can decline to propose fixes; both comment-writing paths have to honour that."""

from __future__ import annotations

import json

from app.services import prompts, review_pipeline, summarise
from tests.conftest import start_review
from tests.fixtures import provision
from tests.test_review_pipeline import FINDINGS, configure

PR_URL = "https://github.com/octo/example/pull/123"


def _create(client, monkeypatch, **payload) -> dict:
    configure(monkeypatch, json.dumps(FINDINGS))
    provision(client)
    body = {"pr_url": PR_URL, "model": "ollama-local:llama3", **payload}
    response = client.post("/api/reviews", json=body)
    assert response.status_code == 202, response.text
    return response.json()


def test_the_flag_defaults_to_true_and_is_echoed_by_the_detail(client, monkeypatch):
    created = _create(client, monkeypatch)

    detail = client.get(f"/api/reviews/{created['id']}").json()

    assert detail["include_fix"] is True


def test_a_review_can_be_created_without_fixes(client, monkeypatch):
    created = _create(client, monkeypatch, include_fix=False)

    detail = client.get(f"/api/reviews/{created['id']}").json()

    assert detail["include_fix"] is False


def test_the_ingest_prompt_receives_the_flag(client, monkeypatch):
    seen: list[bool] = []
    original = prompts.build_system_prompt

    def capture(skills_text, include_fix=True):
        seen.append(include_fix)
        return original(skills_text, include_fix=include_fix)

    # The pipeline imports the module, so patching the attribute is what its call site sees.
    monkeypatch.setattr(review_pipeline.prompts, "build_system_prompt", capture)
    created = _create(client, monkeypatch, include_fix=False)

    start_review(client, PR_URL, "ollama-local:llama3")  # a second, default review
    detail = client.get(f"/api/reviews/{created['id']}").json()

    assert detail["include_fix"] is False
    assert seen and seen[0] is False
    assert True in seen


def test_the_output_contract_drops_the_fix_clause():
    with_fix = prompts.build_output_contract(True)
    without = prompts.build_output_contract(False)

    assert "and the concrete fix" in with_fix
    assert "Do NOT propose a fix" not in with_fix
    assert "and the concrete fix" not in without
    assert "Do NOT propose a fix" in without
    # Everything else is identical: the variants differ by one clause, not by a rewrite.
    assert without.count("- ") == with_fix.count("- ")


def test_the_round_contract_drops_the_fix_clause():
    with_fix = summarise.build_round_contract(True)
    without = summarise.build_round_contract(False)

    assert "and the agreed fix" in with_fix
    assert "do NOT propose a fix" not in with_fix
    assert "and the agreed fix" not in without
    assert "do NOT propose a fix" in without
