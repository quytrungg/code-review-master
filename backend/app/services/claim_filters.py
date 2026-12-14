"""Claims that are false by construction, dropped before a review is published (phase 82).

A rule in the skill library is advice to a model; this table is a decision. Each entry answers a claim
the library already refutes and that was published anyway — the `t` macro's missing import is the
first: `references/frontend-review.md` has said "never import `t`" for weeks, the rule was sharpened
twice, the file was proven to be in the prompt, and the claim still came back in four consecutive runs
of `Thinkei/frontend-core#74917` (declined by the author there, twice as an assertion and twice as a
hedge).

An entry earns its place only with a **declined thread** to point at and a claim that is decidable from
the comment text alone. "Style preference" and "the AC says so" are not decidable, so they stay with the
model. Every drop is reported in the review's notes: a silent filter is worse than a false finding.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable

# The claim is always the same shape: the opening sentence names the i18n macro and pairs it with an
# import/scope/binding word. `t` alone is not a claim (a finding about interpolation is real), and the
# word alone is not either (it must be about `t`), so both are required in one sentence. The phrase list
# proved too brittle: in six runs the model wrote "never imports it", "is not imported", "without a
# visible import", "imports nothing from the translation layer" and "is not in scope".
_MACRO = r"(?:`t`|\bt\s+macro\b|\btag\s*macro\b|\bi18n\s+macro\b)"
_SCOPE_WORD = (
    r"(?:import\w*|scope|scoped|provides?|provider|binding|bindings|translations?|i18n|global)"
)
_CLAIM = re.compile(
    rf"{_MACRO}[^.\n]{{0,160}}{_SCOPE_WORD}|{_SCOPE_WORD}[^.\n]{{0,80}}{_MACRO}",
    re.IGNORECASE,
)
# A finding that *opens* with the `t` observation is dropped whole, even when it concedes the mechanism
# and moves on ("which is correct under the SWC macro. However, …"). The operator has rejected that
# opener twice and reads the comment as the `t` claim either way; every tail so far was question-shaped
# ("Confirm the extracted message id…"), which the library forbids too. A `t` observation further down a
# finding is left alone: that is not this claim.
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class ClaimFilter:
    """One decidable false claim: where it can appear, how it reads, and why it is false."""

    id: str
    path_suffixes: tuple[str, ...]
    pattern: re.Pattern[str]
    reason: str


CLAIM_FILTERS: tuple[ClaimFilter, ...] = (
    ClaimFilter(
        id="t-macro-import",
        path_suffixes=(".ts", ".tsx", ".js", ".jsx"),
        pattern=_CLAIM,
        reason=(
            "`t` is a global SWC macro in this repository: the build injects it into every module, so no "
            "file needs an import and a missing one is not evidence of a missing binding."
        ),
    ),
)


def _first_sentence(text: str) -> str:
    """The claim has to be the finding's own sentence, not a preamble to a different one."""
    return _SENTENCE_END.split((text or "").strip(), maxsplit=1)[0]


def matching_claim(path: str, comment: str) -> ClaimFilter | None:
    """The filter that refutes this finding, or None. The path must match before the text is read."""
    lowered = (path or "").lower()
    sentence = _first_sentence(comment)
    for claim in CLAIM_FILTERS:
        if not lowered.endswith(claim.path_suffixes):
            continue
        if claim.pattern.search(sentence):
            return claim
    return None


def suppress_known_false_claims(findings: Iterable, warnings: list[str]) -> list:
    """Drop the findings a filter refutes, keeping their ids in one warning line.

    `findings` are anchored findings (anything with `path` and `comment`); order is preserved.
    """
    kept: list = []
    dropped: list[ClaimFilter] = []
    for finding in findings:
        claim = matching_claim(getattr(finding, "path", ""), getattr(finding, "comment", ""))
        if claim is None:
            kept.append(finding)
        else:
            dropped.append(claim)
    if dropped:
        ids = ", ".join(sorted({claim.id for claim in dropped}))
        warnings.append(
            f"{len(dropped)} finding(s) were suppressed as known false claims: {ids}."
        )
    return kept
