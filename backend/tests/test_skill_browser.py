"""Reading the skill library through the API — list, one file, and the prompt preview (phase 68).

The browser must never be able to read outside a foundation, and the preview has to be the same call
the pipeline makes, otherwise it would answer a question nobody asked.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from app.services import skills_service

SET_SKILL = "# Base skill\n\nbase entry\n"
NESTED = "# Frontend rules\n\nread the derived guard\n"


def _foundation(name: str, files: dict[str, str]) -> str:
    """Create a foundation under a unique slug — the tests' root is shared across the session."""
    pairs = [(relative, body.encode()) for relative, body in files.items()]
    try:
        return skills_service.create_foundation_from_files(name, pairs).id
    except skills_service.SkillError:
        return skills_service.create_foundation_from_files(f"{name}-{uuid4().hex[:6]}", pairs).id


@pytest.fixture()
def library() -> str:
    return _foundation(
        "browse-me",
        {"SKILL.md": SET_SKILL, "references/frontend-review.md": NESTED},
    )


def test_the_list_names_every_file_with_its_size(client, library):
    response = client.get(f"/api/skills/{library}/files")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["foundation"] == library
    paths = {entry["path"]: entry["chars"] for entry in body["files"]}
    assert paths == {"SKILL.md": len(SET_SKILL), "references/frontend-review.md": len(NESTED)}
    assert body["total_chars"] == len(SET_SKILL) + len(NESTED)


def test_a_nested_file_reads_back_verbatim(client, library):
    response = client.get(
        f"/api/skills/{library}/file", params={"path": "references/frontend-review.md"}
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["path"] == "references/frontend-review.md"
    assert body["content"] == NESTED
    assert body["chars"] == len(NESTED)


@pytest.mark.parametrize(
    "path",
    [
        "../../../etc/passwd",
        "/etc/passwd",
        "references/../../SKILL.md",
        "notes.py",
        ".hidden/file.md",
    ],
)
def test_a_path_outside_the_rules_is_refused(client, library, path):
    response = client.get(f"/api/skills/{library}/file", params={"path": path})

    assert response.status_code == 400, response.text


def test_a_missing_file_is_404(client, library):
    response = client.get(f"/api/skills/{library}/file", params={"path": "references/nope.md"})

    assert response.status_code == 404, response.text
    assert "nope.md" in response.json()["detail"]


def test_an_unknown_foundation_is_404(client):
    response = client.get("/api/skills/ghost-foundation/files")

    assert response.status_code == 404, response.text


def test_the_preview_loads_the_same_bundle_the_pipeline_would(client, library):
    response = client.post(
        f"/api/skills/{library}/preview",
        json={"paths": ["app/src/reports/Canvas.tsx"], "overlays": []},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert "SKILL.md" in body["included"]
    assert "references/frontend-review.md" in body["included"]
    assert body["chars"] == len(body["text"])
    assert body["budget"] > 0
    assert NESTED.strip() in body["text"]


def test_the_preview_layers_a_set_over_the_foundation(client, library):
    set_id = _foundation("browse-set", {"references/extra.md": "set rule\n"})

    response = client.post(
        f"/api/skills/{library}/preview",
        json={"paths": ["app/src/reports/Canvas.tsx"], "overlays": [set_id]},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert "extra.md" in body["included"]
    assert "set rule" in body["text"]


def test_the_preview_refuses_an_unknown_set(client, library):
    response = client.post(
        f"/api/skills/{library}/preview", json={"paths": ["a.tsx"], "overlays": ["ghost-set"]}
    )

    assert response.status_code == 422, response.text
    assert "ghost-set" in response.json()["detail"]


def test_a_long_file_is_truncated_rather_than_refused(client, monkeypatch):
    monkeypatch.setattr(skills_service, "MAX_BROWSER_CHARS", 20)
    foundation = _foundation("browse-big", {"SKILL.md": "x" * 100})

    response = client.get(f"/api/skills/{foundation}/file", params={"path": "SKILL.md"})

    assert response.status_code == 200, response.text
    assert response.json()["content"].endswith("truncated for the browser.")
