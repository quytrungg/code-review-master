"""Skill-library source: what it is configured to be, and what an update would change."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SkillSourceRead(BaseModel):
    """The configured source plus what is installed right now — no network call."""

    configured: bool
    url: str | None = None
    ref: str
    path: str
    installed_version: str | None = None
    file_count: int = 0
    # False on a serverless deployment, or when the directory exists but is not writable.
    writable: bool = False
    git_available: bool = False


class SkillSourceCheck(BaseModel):
    """A comparison only: nothing on disk is replaced by a check.

    `ok: false` is the normal shape for "this machine cannot read the source" — the page has to be
    able to explain that without pretending the library changed.
    """

    ok: bool
    detail: str
    installed_version: str | None = None
    remote_version: str | None = None
    update_available: bool = False
    warnings: list[str] = Field(default_factory=list)


class SkillSourceUpdate(BaseModel):
    """The result of replacing the library. `updated: false` with `ok: true` means "already newer"."""

    ok: bool
    updated: bool = False
    from_version: str | None = None
    to_version: str | None = None
    files: int = 0
    backup: str | None = None
    detail: str
    warnings: list[str] = Field(default_factory=list)
