"""Skill sets: small folders layered over the base foundation at prompt time (phase 65).

A foundation replaces the whole rule set, so an addition used to mean copying the library. A *set* is
merged instead: same relative path replaces a base file, a new path is added, nothing is written to
disk — which is what lets a review combine `code-review` with a handful of local rules.
"""

from __future__ import annotations

import json
from uuid import uuid4

from app.services import review_pipeline, skill_loader, skills_service
from tests.fixtures import provision
from tests.test_review_pipeline import FINDINGS, configure

PR_URL = "https://github.com/octo/example/pull/123"


def _make_set(name: str, files: dict[str, str]) -> str:
    """Create a set under a unique slug — the tests' foundation root is shared across the session."""
    pairs = [(relative, body.encode()) for relative, body in files.items()]
    try:
        return skills_service.create_foundation_from_files(name, pairs).id
    except skills_service.SkillError:
        return skills_service.create_foundation_from_files(f"{name}-{uuid4().hex[:6]}", pairs).id


def _base(root):
    (root / "references").mkdir(parents=True)
    (root / "SKILL.md").write_text("# Base skill\n\nbase entry\n", encoding="utf-8")
    (root / "references" / "frontend.md").write_text("base frontend rules\n", encoding="utf-8")
    (root / "references" / "backend.md").write_text("base backend rules\n", encoding="utf-8")
    return root


def test_a_set_replaces_a_base_file_by_relative_path(tmp_path):
    base = _base(tmp_path / "base")
    overlay = tmp_path / "set"
    (overlay / "references").mkdir(parents=True)
    (overlay / "references" / "frontend.md").write_text("set frontend rules\n", encoding="utf-8")

    bundle = skill_loader.load_bundle({"tsx"}, root=base, overlays=[overlay], max_chars=200_000)

    assert "set frontend rules" in bundle.text
    assert "base frontend rules" not in bundle.text, "the set must win on a shared path"
    assert "base backend rules" in bundle.text, "untouched base files stay"


def test_a_set_adds_a_file_the_base_does_not_have(tmp_path):
    base = _base(tmp_path / "base")
    overlay = tmp_path / "set"
    (overlay / "references").mkdir(parents=True)
    (overlay / "references" / "extra.md").write_text("extra decline rules\n", encoding="utf-8")

    bundle = skill_loader.load_bundle({"tsx"}, root=base, overlays=[overlay], max_chars=200_000)

    assert "extra decline rules" in bundle.text
    assert "references/extra.md" in bundle.included


def test_without_overlays_the_bundle_is_the_base_alone(tmp_path):
    base = _base(tmp_path / "base")

    plain = skill_loader.load_bundle({"tsx"}, root=base, max_chars=200_000)
    empty = skill_loader.load_bundle({"tsx"}, root=base, overlays=[], max_chars=200_000)

    assert plain.text == empty.text
    assert sorted(plain.included) == sorted(empty.included)
    assert "base frontend rules" in plain.text


def test_the_base_entry_file_still_leads_when_a_set_is_layered(tmp_path):
    base = _base(tmp_path / "base")
    overlay = tmp_path / "set"
    (overlay / "references").mkdir(parents=True)
    (overlay / "references" / "extra.md").write_text("extra\n", encoding="utf-8")

    bundle = skill_loader.load_bundle({"tsx"}, root=base, overlays=[overlay], max_chars=200_000)

    assert bundle.text.index("base entry") < bundle.text.index("extra")


def test_a_review_stores_its_sets_and_echoes_them(client, monkeypatch):
    configure(monkeypatch, json.dumps(FINDINGS))
    provision(client)
    set_id = _make_set("frontend-declines", {"references/declines.md": "decline rules\n"})

    response = client.post(
        "/api/reviews",
        json={"pr_url": PR_URL, "model": "ollama-local:llama3", "skill_overlays": [set_id]},
    )

    assert response.status_code == 202, response.text
    detail = client.get(f"/api/reviews/{response.json()['id']}").json()
    assert detail["skill_overlays"] == [set_id]


def test_a_review_without_sets_echoes_an_empty_list(client, monkeypatch):
    configure(monkeypatch, json.dumps(FINDINGS))
    provision(client)

    response = client.post("/api/reviews", json={"pr_url": PR_URL, "model": "ollama-local:llama3"})

    assert response.status_code == 202, response.text
    assert client.get(f"/api/reviews/{response.json()['id']}").json()["skill_overlays"] == []


def test_an_unknown_set_is_rejected_rather_than_ignored(client, monkeypatch):
    configure(monkeypatch, json.dumps(FINDINGS))
    provision(client)

    response = client.post(
        "/api/reviews",
        json={"pr_url": PR_URL, "model": "ollama-local:llama3", "skill_overlays": ["ghost-set"]},
    )

    assert response.status_code == 422, response.text
    assert "ghost-set" in response.json()["detail"]
    # Nothing half-created: no review row was left behind for a request that named a missing set.
    assert client.get("/api/reviews").json() == []


def test_ingest_merges_the_sets_into_the_bundle(client, monkeypatch):
    configure(monkeypatch, json.dumps(FINDINGS))
    provision(client)
    set_id = _make_set("frontend-declines", {"references/declines.md": "decline rules\n"})
    seen: list[list] = []
    original = skill_loader.load_bundle

    def capture(hints=None, max_chars=None, root=None, overlays=None):
        seen.append(list(overlays or []))
        return original(hints=hints, max_chars=max_chars, root=root, overlays=overlays)

    monkeypatch.setattr(review_pipeline.skill_loader, "load_bundle", capture)
    response = client.post(
        "/api/reviews",
        json={"pr_url": PR_URL, "model": "ollama-local:llama3", "skill_overlays": [set_id]},
    )

    assert response.status_code == 202, response.text
    assert seen, "the ingest prompt was never built"
    assert [path.name for path in seen[0]] == [set_id]


def test_dump_and_parse_round_trip_and_deduplicate():
    stored = skills_service.dump_overlays(["a", "a", " b ", ""])

    assert skills_service.parse_overlays(stored) == ["a", "b"]
    assert skills_service.dump_overlays([]) is None
    assert skills_service.parse_overlays(None) == []
    assert skills_service.parse_overlays("not json") == []
