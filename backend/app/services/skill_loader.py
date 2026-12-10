"""Local skill ingestion.

The skill folder is a library of markdown rule sets; it is far larger than a prompt budget.
The loader therefore always ships the entry file, then spends the remaining budget on the
reference files most relevant to the changed file set.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from app.core.config import get_settings

SKILL_SUFFIXES = {".md", ".txt", ".yml"}
ENTRY_NAMES = ("SKILL.md", "skill.md", "README.md")
# Reference files that hold the review contract itself rather than one domain's rules.
CORE_TERMS = (
    "rubric",
    "verification",
    "output",
    "drafting",
    "google-style",
    "github-review-posting",
)
# Within the contract, the spine comes first: the decision procedure, then what a claim has to prove, then
# how it is posted and written. `essential-checks` is a domain checklist and competes as a domain file.
CORE_PRIORITY = (
    "review-rubric",
    "rule-verification",
    "github-review-posting",
    "output-and-drafting",
    "google-style",
)
# A hint that only names the language is true of every file in the domain, so it must not outweigh a hint
# that names the module (`workflow`, `leave`, `heroflow`, `reports`). Weighting them equally let the Ruby
# subject files push out the workflow-engine ones on every Ruby change (phase 78).
GENERIC_HINTS = frozenset(
    {
        "ruby", "rails", "backend", "frontend", "typescript", "javascript", "react", "css",
        "python", "go", "sql", "ci", "config",
    }
)
DEFAULT_MAX_CHARS = 80_000
# The share of the budget the contract files may claim before a domain file gets a turn.
CORE_SHARE = 0.7


@dataclass
class SkillBundle:
    text: str
    included: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)

    @property
    def total_chars(self) -> int:
        return len(self.text)


def skill_root() -> Path:
    return get_settings().resolved_skills_dir


def skill_files(root: Path | None = None) -> list[Path]:
    """Every `.md`/`.txt` file under the skill directory, ordered for stable prompts."""
    base = root or skill_root()
    if not base.is_dir():
        return []
    return sorted(
        path
        for path in base.rglob("*")
        if path.is_file() and path.suffix.lower() in SKILL_SUFFIXES and not path.name.startswith(".")
    )


def manifest(root: Path | None = None) -> list[str]:
    base = root or skill_root()
    return [str(path.relative_to(base)) for path in skill_files(base)]


def _tokens(relative_path: str) -> set[str]:
    return {token for token in re.findall(r"[a-z0-9]+", relative_path.lower()) if len(token) > 2}


def _score(relative_path: str, hints: set[str]) -> int:
    tokens = _tokens(relative_path)
    matched = tokens & hints
    # A module token is worth four language tokens: the language applies to every subject file, the module
    # applies to one domain's.
    score = sum(1 if token in GENERIC_HINTS else 4 for token in matched)
    lower = relative_path.lower()
    score += sum(2 for term in CORE_TERMS if term in lower)
    if relative_path.count("/") == 0:
        score += 1
    # A router is the way into its domain, so it outranks the subject files it routes to.
    if relative_path.endswith("-review.md") and matched - GENERIC_HINTS:
        score += 2
    return score


def _is_core(relative_path: str) -> bool:
    """True for a file that holds the review contract rather than one domain's rules."""
    lower = relative_path.lower()
    return any(term in lower for term in CORE_TERMS)


def _size(path: Path) -> int:
    """Bytes on disk, used only to break a relevance tie in favour of the smaller file."""
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _cap(text: str, limit: int) -> tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    cut = text.rfind("\n", 0, limit)
    return text[: cut if cut > 0 else limit] + "\n\n[… truncated to fit the prompt budget …]", True


def _merged_files(base: Path, overlays: list[Path] | None) -> list[tuple[str, Path]]:
    """`(relative_path, absolute_path)` for the base plus each overlay, overlay winning (phase 65).

    Keyed by relative path on purpose: a set can *replace* a base file by shipping the same relative
    path, or *add* one by shipping a new path. Nothing is copied to disk — the merge exists only for
    the prompt that is being built.
    """
    merged: dict[str, Path] = {str(path.relative_to(base)): path for path in skill_files(base)}
    for overlay in overlays or []:
        for path in skill_files(overlay):
            merged[str(path.relative_to(overlay))] = path
    return sorted(merged.items())


def load_bundle(
    hints: set[str] | None = None,
    max_chars: int | None = None,
    root: Path | None = None,
    overlays: list[Path] | None = None,
) -> SkillBundle:
    """Aggregate skill files into one prompt block within a character budget.

    `overlays` are extra skill folders layered over `root` (phase 65): same relative path replaces,
    a new path is added. Without overlays the output is exactly what it was before.
    """
    hints = hints or set()
    budget = max_chars if max_chars is not None else get_settings().skills_max_chars
    base = root or skill_root()
    files = _merged_files(base, overlays)
    if not files:
        return SkillBundle(text="", included=[], skipped=[])

    entries = [
        (relative, path)
        for relative, path in files
        if path.name in ENTRY_NAMES and "/" not in relative
    ]
    entry_relatives = {relative for relative, _ in entries}

    def _core_rank(item: tuple[str, Path]) -> tuple[int, int, str]:
        lower = item[0].lower()
        priority = next(
            (index for index, name in enumerate(CORE_PRIORITY) if name in lower), len(CORE_PRIORITY)
        )
        return (priority, _size(item[1]), item[0])

    def rank(item: tuple[str, Path]) -> tuple[int, int, str]:
        # Equal relevance is broken by size: with a saturated budget a smaller file ships whole where a
        # larger one would eat the remaining room, and the alphabet decided that before (phase 77).
        return (-_score(item[0], hints), _size(item[1]), item[0])

    # The review contract ships before any domain's rules, and it may not spend the whole budget: sorting
    # everything by score alone let a large domain file starve `rule-verification.md`, and letting the
    # contract go first without a share leaves a React change with no React rules (phase 77).
    candidates = [(relative, path) for relative, path in files if relative not in entry_relatives]
    core = sorted((item for item in candidates if _is_core(item[0])), key=_core_rank)
    domain = sorted((item for item in candidates if not _is_core(item[0])), key=rank)

    chunks: list[str] = []
    included: list[str] = []
    skipped: list[str] = []
    remaining = budget

    def pack(relative: str, path: Path, allowance: int) -> None:
        nonlocal remaining
        try:
            body = path.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            skipped.append(relative)
            return
        if not body:
            skipped.append(relative)
            return

        heading = f"## Skill file: {relative}\n\n"
        block = heading + body + "\n"
        if len(block) > min(remaining, allowance):
            if not included and remaining > 1000:
                # Always honour the entry file even if it alone exceeds the budget.
                capped, _ = _cap(block, remaining)
                chunks.append(capped)
                included.append(relative)
                remaining -= len(capped)
            else:
                skipped.append(relative)
            return

        chunks.append(block)
        included.append(relative)
        remaining -= len(block)

    for relative, path in entries:
        pack(relative, path, remaining)
    # The share is cumulative: each contract file spends from the same allowance, so the domain keeps the
    # rest. A per-file check against the whole allowance let five contract files use 90% of the budget.
    core_allowance = max(0, int(budget * CORE_SHARE) - (budget - remaining))
    for relative, path in core:
        before = remaining
        pack(relative, path, core_allowance)
        core_allowance -= before - remaining
    for relative, path in domain:
        pack(relative, path, remaining)

    header = (
        "# Review standards\n\n"
        "The following rule sets were loaded from the repository's local skill library. "
        "They define the standard this review is held to.\n\n"
    )
    return SkillBundle(text=header + "\n".join(chunks), included=included, skipped=skipped)
