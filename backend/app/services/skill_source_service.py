"""Refresh the review-skill library from its git source, without risking the working copy.

The library the app reviews with is a directory of markdown (`SKILLS_DIR`). Nothing refreshed it:
the shipped bundle was skill version 1.17.1 while the hub's `main` was 1.35.0, and in Docker the
entrypoint seeds `/data` only on the first start, so a rebuilt image with an old volume kept the old
skills indefinitely.

Three properties this module is built around:

1. **A check touches nothing.** It clones into a temp directory and compares versions.
2. **An update validates before it replaces.** The clone, the `SKILL.md` read and the version parse
   all happen outside the live directory; nothing is written there until the incoming tree is known
   good.
3. **A refusal is a warning, not an exception.** No `git`, no network, no permission on the source
   repository — each returns `ok: false` with git's own words, and the installed library is left
   exactly as it was. The operator keeps reviewing with the version they have.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import get_settings
from app.schemas.skill_source import SkillSourceCheck, SkillSourceRead, SkillSourceUpdate
from app.services.skills_service import READ_ONLY_DETAIL, SkillError

logger = logging.getLogger(__name__)

__all__ = ["check", "installed_version", "is_writable", "status", "update"]

_VERSION_RE = re.compile(r"^version:\s*(\S+)\s*$", re.MULTILINE)
_ENTRY = "SKILL.md"


def _root() -> Path:
    return get_settings().resolved_skills_dir


def installed_version(root: Path | None = None) -> str | None:
    """The `version:` stamp of the installed library, or None when it cannot be read."""
    entry = (root or _root()) / _ENTRY
    try:
        text = entry.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    match = _VERSION_RE.search(text)
    return match.group(1) if match else None


def _file_count(root: Path) -> int:
    try:
        return sum(1 for path in root.rglob("*") if path.is_file())
    except OSError:
        return 0


def is_writable() -> bool:
    """A serverless deployment has no writable skill directory; the feature is off there."""
    if get_settings().serverless:
        return False
    root = _root()
    if not root.is_dir():
        return False
    return os.access(root, os.W_OK)


def _git_available() -> bool:
    return shutil.which("git") is not None


def _run_git(args: list[str], timeout: int) -> tuple[int, str]:
    """Run git without ever prompting: a repository this machine cannot read must fail, not hang."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "true"}
    try:
        completed = subprocess.run(  # noqa: S603 - fixed argv, no shell
            ["git", *args],
            env=env,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return 1, f"git timed out after {timeout}s"
    except OSError as exc:  # git vanished between the check and the call
        return 1, f"git could not be started: {exc}"
    output = (completed.stderr or completed.stdout or "").strip()
    return completed.returncode, output.splitlines()[-1] if output else ""


def _short(detail: str, limit: int = 300) -> str:
    return detail if len(detail) <= limit else detail[:limit] + "…"


def _clone_source(destination: Path) -> tuple[bool, str]:
    """Shallow-clone the configured ref into `destination`. Returns (ok, detail)."""
    config = get_settings()
    if not _git_available():
        return False, "git is not installed on this machine, so the library cannot be fetched."
    if not config.skills_source_url:
        return False, "No library source is configured (SKILLS_SOURCE_URL is empty)."

    code, output = _run_git(
        [
            "clone",
            "--depth",
            "1",
            "--branch",
            config.skills_source_ref,
            config.skills_source_url,
            str(destination),
        ],
        config.skills_source_timeout_s,
    )
    if code != 0:
        return False, _short(f"Could not read the source repository: {output}")
    return True, ""


def _source_tree(clone: Path) -> Path:
    return clone / get_settings().skills_source_path


def status() -> SkillSourceRead:
    """Configuration and the installed version. No network, so the page can render offline."""
    config = get_settings()
    root = _root()
    return SkillSourceRead(
        configured=bool(config.skills_source_url),
        url=config.skills_source_url,
        ref=config.skills_source_ref,
        path=config.skills_source_path,
        installed_version=installed_version(root),
        file_count=_file_count(root),
        writable=is_writable(),
        git_available=_git_available(),
    )


def check() -> SkillSourceCheck:
    """Compare the installed library with the source. Never writes to the library."""
    config = get_settings()
    current = installed_version()
    if not config.skills_source_url:
        return SkillSourceCheck(
            ok=False,
            detail="No library source is configured. Set SKILLS_SOURCE_URL to enable updates.",
            installed_version=current,
        )

    with tempfile.TemporaryDirectory(prefix="skill-source-") as workdir:
        clone = Path(workdir) / "source"
        ok, detail = _clone_source(clone)
        if not ok:
            return SkillSourceCheck(
                ok=False,
                detail=detail,
                installed_version=current,
                warnings=["The installed library was not changed."],
            )

        tree = _source_tree(clone)
        remote = installed_version(tree)
        if remote is None:
            return SkillSourceCheck(
                ok=False,
                detail=(
                    f"The source has no readable {config.skills_source_path}/{_ENTRY}, so it is not "
                    "a review-skill library."
                ),
                installed_version=current,
                warnings=["The installed library was not changed."],
            )
        changed = remote != current
        return SkillSourceCheck(
            ok=True,
            detail=(
                f"{current or 'unversioned'} installed, {remote} available"
                if changed
                else f"Up to date at {remote}"
            ),
            installed_version=current,
            remote_version=remote,
            update_available=changed,
        )


def _backup_path(root: Path) -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S")
    candidate = root.with_name(f"{root.name}.bak-{stamp}")
    index = 1
    while candidate.exists():
        candidate = root.with_name(f"{root.name}.bak-{stamp}-{index}")
        index += 1
    return candidate


def update() -> SkillSourceUpdate:
    """Replace the installed library with the source's copy, or explain why it was left alone.

    The sequence is: copy the incoming tree beside the live one → move the live tree aside as a
    backup → rename the incoming tree into place. A failure at any step leaves a directory that can
    be restored by moving the backup back, and the response says where it is.
    """
    config = get_settings()
    if config.serverless:
        raise SkillError(READ_ONLY_DETAIL, 403)
    if not config.skills_source_url:
        raise SkillError(
            "No library source is configured. Set SKILLS_SOURCE_URL to enable updates.", 422
        )

    root = _root()
    current = installed_version(root)
    # A missing library is created by the first update; an existing one must be writable.
    if root.exists() and not os.access(root, os.W_OK):
        raise SkillError(f"{root} is not writable by this process.", 403)

    with tempfile.TemporaryDirectory(prefix="skill-source-") as workdir:
        clone = Path(workdir) / "source"
        ok, detail = _clone_source(clone)
        if not ok:
            logger.info("Skill source update skipped: %s", detail)
            return SkillSourceUpdate(
                ok=False,
                from_version=current,
                detail=detail,
                warnings=["The installed library was not changed."],
            )

        source_tree = _source_tree(clone)
        remote = installed_version(source_tree)
        if remote is None or not (source_tree / _ENTRY).is_file():
            return SkillSourceUpdate(
                ok=False,
                from_version=current,
                detail=(
                    f"The source has no {config.skills_source_path}/{_ENTRY}, so it is not a "
                    "review-skill library. Nothing was changed."
                ),
                warnings=["The installed library was not changed."],
            )

        incoming = root.with_name(f"{root.name}.new-{os.getpid()}")
        if incoming.exists():
            shutil.rmtree(incoming)
        shutil.copytree(source_tree, incoming)

        backup: Path | None = None
        try:
            if root.exists():
                backup = _backup_path(root)
                root.rename(backup)
            incoming.rename(root)
        except OSError as exc:
            # Put the previous library back before reporting: the operator must not be left with a
            # missing skill directory because a rename failed.
            if backup is not None and backup.exists() and not root.exists():
                backup.rename(root)
            if incoming.exists():
                shutil.rmtree(incoming, ignore_errors=True)
            logger.warning("Skill source update failed during the swap: %s", exc)
            return SkillSourceUpdate(
                ok=False,
                from_version=current,
                detail=f"The library could not be replaced: {exc}",
                warnings=["The installed library was not changed."],
            )

    files = _file_count(root)
    return SkillSourceUpdate(
        ok=True,
        updated=True,
        from_version=current,
        to_version=remote,
        files=files,
        backup=str(backup) if backup else None,
        detail=f"Updated {current or 'unversioned'} → {remote} ({files} files).",
    )
