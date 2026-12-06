"""Skill-library source: an update replaces the library, a refusal never touches it.

Every case drives real git against a `file://` repository created in `tmp_path`, so the tests prove
the clone/validate/swap path rather than a mock of it.
"""

from __future__ import annotations

import hashlib
import subprocess
from pathlib import Path

import pytest

from app.core.config import get_settings
from app.services import skill_source_service
from app.services.skills_service import SkillError

ENTRY = "SKILL.md"


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(
        [
            "git",
            "-c",
            "user.email=tests@example.com",
            "-c",
            "user.name=Tests",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        cwd=cwd,
        check=True,
        capture_output=True,
        text=True,
    )


def _make_source(tmp_path: Path, version: str | None = "2.0.0", *, entry: bool = True) -> Path:
    """A repository shaped like the hub: `<path>/SKILL.md` plus a reference file."""
    repo = tmp_path / "hub"
    skill = repo / "skills" / "code-review"
    skill.mkdir(parents=True)
    if entry:
        front = f"---\nname: code-review\nversion: {version}\n---\n" if version else "---\nname: x\n---\n"
        (skill / ENTRY).write_text(front + "\n# Rules\n\nNew rules.\n", encoding="utf-8")
        (skill / "references").mkdir()
        (skill / "references" / "fresh.md").write_text("# fresh\n", encoding="utf-8")
    else:
        # Something must be committed for the repository to exist at all; the point of this case is
        # that the entry file is missing, not that the tree is empty.
        (skill / "notes.md").write_text("# notes\n", encoding="utf-8")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "skill v2")
    return repo


@pytest.fixture()
def installed(tmp_path, monkeypatch):
    """A live library at version 1.0.0, isolated from the session's shared SKILLS_DIR."""
    root = tmp_path / "live"
    root.mkdir()
    (root / ENTRY).write_text("---\nname: code-review\nversion: 1.0.0\n---\n\n# Old\n", encoding="utf-8")
    (root / "references").mkdir()
    (root / "references" / "old.md").write_text("# old\n", encoding="utf-8")
    monkeypatch.setattr(get_settings(), "skills_dir", str(root))
    return root


def snapshot(root: Path) -> dict[str, str]:
    """Path → sha256, so "nothing changed" is a fact rather than an impression."""
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_status_reports_the_installed_version_and_the_source(installed, tmp_path, monkeypatch):
    repo = _make_source(tmp_path)
    monkeypatch.setattr(get_settings(), "skills_source_url", str(repo))

    body = skill_source_service.status()

    assert body.configured is True
    assert body.installed_version == "1.0.0"
    assert body.file_count == 2
    assert body.ref == "main"
    assert body.path == "skills/code-review"


def test_check_sees_a_newer_version_without_touching_the_library(installed, tmp_path, monkeypatch):
    repo = _make_source(tmp_path)
    monkeypatch.setattr(get_settings(), "skills_source_url", str(repo))
    before = snapshot(installed)

    result = skill_source_service.check()

    assert result.ok is True
    assert (result.installed_version, result.remote_version) == ("1.0.0", "2.0.0")
    assert result.update_available is True
    assert snapshot(installed) == before


def test_check_says_up_to_date_when_the_versions_match(installed, tmp_path, monkeypatch):
    repo = _make_source(tmp_path, version="1.0.0")
    monkeypatch.setattr(get_settings(), "skills_source_url", str(repo))

    result = skill_source_service.check()

    assert result.ok is True
    assert result.update_available is False
    assert "Up to date" in result.detail


def test_update_replaces_the_tree_and_keeps_a_backup(installed, tmp_path, monkeypatch):
    repo = _make_source(tmp_path)
    monkeypatch.setattr(get_settings(), "skills_source_url", str(repo))

    result = skill_source_service.update()

    assert result.ok is True and result.updated is True
    assert (result.from_version, result.to_version) == ("1.0.0", "2.0.0")
    assert result.files == 2
    # The new library is what is on disk, the old one is recoverable beside it.
    assert skill_source_service.installed_version() == "2.0.0"
    assert (installed / "references" / "fresh.md").is_file()
    assert not (installed / "references" / "old.md").exists()
    assert result.backup is not None
    backup = Path(result.backup)
    assert backup.is_dir() and (backup / "references" / "old.md").is_file()


def test_an_unreadable_source_is_a_warning_and_changes_nothing(installed, monkeypatch):
    monkeypatch.setattr(
        get_settings(), "skills_source_url", "file:///nonexistent/does-not-exist.git"
    )
    before = snapshot(installed)

    checked = skill_source_service.check()
    updated = skill_source_service.update()

    assert checked.ok is False
    assert "Could not read the source repository" in checked.detail
    assert checked.warnings == ["The installed library was not changed."]
    assert updated.ok is False and updated.updated is False
    assert updated.warnings == ["The installed library was not changed."]
    assert snapshot(installed) == before
    assert skill_source_service.installed_version() == "1.0.0"


def test_a_source_without_an_entry_file_is_refused(installed, tmp_path, monkeypatch):
    repo = _make_source(tmp_path, entry=False)
    monkeypatch.setattr(get_settings(), "skills_source_url", str(repo))
    before = snapshot(installed)

    checked = skill_source_service.check()
    updated = skill_source_service.update()

    assert checked.ok is False and "not a review-skill library" in checked.detail
    assert updated.ok is False and updated.updated is False
    assert snapshot(installed) == before


def test_an_unconfigured_source_asks_for_configuration(installed, monkeypatch):
    monkeypatch.setattr(get_settings(), "skills_source_url", None)

    checked = skill_source_service.check()

    assert checked.ok is False
    assert "SKILLS_SOURCE_URL" in checked.detail
    with pytest.raises(SkillError) as refused:
        skill_source_service.update()
    assert refused.value.status_code == 422


def test_a_serverless_deployment_cannot_update(installed, tmp_path, monkeypatch):
    repo = _make_source(tmp_path)
    monkeypatch.setattr(get_settings(), "skills_source_url", str(repo))
    monkeypatch.setattr(get_settings(), "serverless", True)

    assert skill_source_service.status().writable is False
    with pytest.raises(SkillError) as refused:
        skill_source_service.update()
    assert refused.value.status_code == 403
    assert skill_source_service.installed_version() == "1.0.0"


# --- HTTP contract -------------------------------------------------------------------------------


def test_the_routes_expose_status_check_and_update(client, installed, tmp_path, monkeypatch):
    repo = _make_source(tmp_path)
    monkeypatch.setattr(get_settings(), "skills_source_url", str(repo))

    status = client.get("/api/skills/source")
    checked = client.post("/api/skills/source/check")
    updated = client.post("/api/skills/source/update")

    assert status.status_code == 200 and status.json()["installed_version"] == "1.0.0"
    assert checked.status_code == 200 and checked.json()["update_available"] is True
    assert updated.status_code == 200
    assert updated.json()["to_version"] == "2.0.0"
    assert client.get("/api/skills/source").json()["installed_version"] == "2.0.0"


def test_the_update_route_maps_a_read_only_deployment_to_403(client, installed, monkeypatch):
    monkeypatch.setattr(get_settings(), "skills_source_url", "file:///whatever")
    monkeypatch.setattr(get_settings(), "serverless", True)

    response = client.post("/api/skills/source/update")

    assert response.status_code == 403
    assert "read-only" in response.json()["detail"]
