"""The known-false-claim filter: the four texts it was written from, and the controls that must survive."""

from __future__ import annotations

from types import SimpleNamespace

from app.services import claim_filters


def _finding(path: str, comment: str) -> SimpleNamespace:
    return SimpleNamespace(path=path, comment=comment)


# The claim as the model produced it in four consecutive runs of frontend-core#74917.
TEXTS = (
    "**Medium.** The `t` macro is used here, but the file never imports it, so this throws a "
    "`ReferenceError` at render whenever the condition tree is empty.",
    "**[Low]** The `t` macro is used here but is not imported in this file. The import list at the top "
    "covers `react` and the design system.",
    "**[Low]** The `t` macro is used here without a visible import in this file. If the module does not "
    "provide it globally, this file will fail to compile.",
    "**[Low]** The `t` macro is used here, but this file never imports `t`. The SWC build injects it, so "
    "the call is not broken, but a reader has no signal.",
)


def test_every_text_the_model_produced_is_suppressed():
    for text in TEXTS:
        assert claim_filters.matching_claim(
            "apps/hr-web-app/src/modules/heroFlow/components/OverlappingWorkflows/OverlapConditionSummary.tsx",
            text,
        ), text


def test_a_real_missing_import_for_another_identifier_survives():
    survived = (
        "**High.** `useOverlapCheck` is called but never imported in this file, so the hook is "
        "undefined at runtime.",
        "**Medium.** `Box` is used on line 80 without an import from the design system.",
        "**Low.** The `t` calls here duplicate the copy the parent already passes; delete the wrapper.",
    )
    for text in survived:
        assert claim_filters.matching_claim("src/app/Thing.tsx", text) is None, text


def test_a_ruby_path_is_never_filtered():
    assert (
        claim_filters.matching_claim(
            "app/services/workflow_definition_services/duplicate_task_check.rb",
            "**Low.** `t` is used here but is not imported in this file.",
        )
        is None
    )


def test_the_drop_is_reported_once_and_the_order_is_kept():
    findings = [
        _finding("src/a.tsx", TEXTS[0]),
        _finding("src/b.tsx", "**Medium.** A real finding about the stale-response guard."),
        _finding("src/c.tsx", TEXTS[3]),
    ]
    warnings: list[str] = []

    kept = claim_filters.suppress_known_false_claims(findings, warnings)

    assert [finding.path for finding in kept] == ["src/b.tsx"]
    assert warnings == ["2 finding(s) were suppressed as known false claims: t-macro-import."]


def test_a_review_with_nothing_suppressed_adds_no_warning():
    warnings: list[str] = []
    findings = [_finding("src/b.tsx", "**Medium.** A real finding.")]

    assert claim_filters.suppress_known_false_claims(findings, warnings) == findings
    assert warnings == []


def test_a_finding_that_opens_with_the_t_note_is_dropped_even_when_it_concedes():
    """Review 247/248 opened with the note, conceded it, then pivoted to a question about a message id."""
    text = (
        "**Low** — The `t` macro is used here without an import, which is consistent with the "
        "repository's SWC injection convention and is not itself a defect. However, the string "
        "`No conditions` is a new message id with no entry in the `en-AU` base locale file."
    )
    assert claim_filters.matching_claim("src/Thing.tsx", text) is not None


def test_a_t_observation_further_down_a_finding_is_left_alone():
    text = (
        "**Medium.** The subtitle is built from `Intl.formatMessage` while the heading uses the macro, "
        "so the two resolve differently. The `t` call above needs no import, but the mismatch is real."
    )
    assert claim_filters.matching_claim("src/Thing.tsx", text) is None


def test_every_phrasing_the_model_invented_is_covered():
    """Six runs, six wordings — the filter keys on the subject, not on the phrasing."""
    texts = (
        "**[Low]** The `t` macro is used here, but the file imports nothing from the translation layer "
        "and the other call sites in this module do the same.",
        "**[Low]** `t` is used here without an import, which is correct under the SWC macro.",
        "**Low.** The `t` macro may be out of scope for this component; confirm the sibling pattern.",
        "**Medium.** This file calls `t` with no provider of the tag function in scope.",
    )
    for text in texts:
        assert claim_filters.matching_claim("src/Thing.tsx", text), text
