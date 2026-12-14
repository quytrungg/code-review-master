from __future__ import annotations

from pathlib import Path

from app.services import skill_loader


def make_root(tmp_path):
    (tmp_path / "SKILL.md").write_text("# Entry\n\nContract goes here.", encoding="utf-8")
    references = tmp_path / "references"
    references.mkdir()
    (references / "ruby-and-rails.md").write_text("Ruby rules " * 50, encoding="utf-8")
    (references / "frontend-review.md").write_text("React rules", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("plain text rules", encoding="utf-8")
    (tmp_path / "ignored.json").write_text("{}", encoding="utf-8")
    return tmp_path


def test_discovery_only_returns_markdown_and_text(tmp_path):
    root = make_root(tmp_path)
    names = {path.name for path in skill_loader.skill_files(root)}
    assert names == {"SKILL.md", "ruby-and-rails.md", "frontend-review.md", "notes.txt"}


def test_budget_keeps_the_entry_file_and_drops_the_rest(tmp_path):
    root = make_root(tmp_path)
    bundle = skill_loader.load_bundle(hints=set(), max_chars=70, root=root)
    assert bundle.included == ["SKILL.md"]
    assert bundle.skipped, "expected the reference files to be reported as skipped"
    assert len(bundle.skipped) == 3


def test_full_budget_includes_everything(tmp_path):
    root = make_root(tmp_path)
    bundle = skill_loader.load_bundle(hints={"ruby", "rails"}, max_chars=10_000, root=root)
    assert set(bundle.included) == {"SKILL.md", "references/ruby-and-rails.md", "references/frontend-review.md", "notes.txt"}
    assert bundle.included[0] == "SKILL.md"
    assert "## Skill file: SKILL.md" in bundle.text
    assert "Review standards" in bundle.text


def test_matching_hints_rank_a_reference_earlier(tmp_path):
    root = make_root(tmp_path)
    bundle = skill_loader.load_bundle(hints={"react", "frontend"}, max_chars=10_000, root=root)
    assert bundle.included.index("references/frontend-review.md") < bundle.included.index(
        "references/ruby-and-rails.md"
    )


def test_real_skill_library_loads_within_budget():
    bundle = skill_loader.load_bundle(hints={"ruby", "rails", "backend"}, max_chars=20_000)
    assert bundle.included, "expected skill files from the repository code-review folder"
    assert bundle.total_chars <= 20_000 + 1_000
    assert any(name.endswith("SKILL.md") for name in bundle.included)
    assert "Review standards" in bundle.text


def test_manifest_lists_relative_paths():
    entries = skill_loader.manifest()
    assert any(name.endswith("SKILL.md") for name in entries)
    assert all(not name.startswith("/") for name in entries)


def test_missing_directory_returns_empty_bundle(tmp_path):
    bundle = skill_loader.load_bundle(max_chars=1000, root=tmp_path / "nope")
    assert bundle.included == [] and bundle.text == ""

def test_a_relevance_tie_prefers_the_smaller_file(tmp_path):
    root = tmp_path
    (root / "SKILL.md").write_text("# Entry", encoding="utf-8")
    references = root / "references"
    references.mkdir()
    (references / "aaa-notes.md").write_text("long " * 400, encoding="utf-8")
    (references / "zzz-notes.md").write_text("short", encoding="utf-8")

    bundle = skill_loader.load_bundle(hints=set(), max_chars=len("# Entry") + 120, root=root)

    assert "references/zzz-notes.md" in bundle.included
    assert "references/aaa-notes.md" in bundle.skipped


def test_the_contract_ships_before_a_bigger_domain_file(tmp_path):
    root = tmp_path
    (root / "SKILL.md").write_text("# Entry", encoding="utf-8")
    references = root / "references"
    references.mkdir()
    (references / "review-rubric.md").write_text("rubric rules", encoding="utf-8")
    (references / "frontend-review.md").write_text("react " * 400, encoding="utf-8")

    # The budget is a toy on purpose: the contract must be tried first, and the 2,400-character domain
    # file must not fit in what is left. The contract's share is a share of `max_chars`, so the budget
    # has to be big enough for its own cap to hold one small file (phase 81 lowered the cap to 0.55).
    bundle = skill_loader.load_bundle(hints={"react", "frontend"}, max_chars=300, root=root)

    assert bundle.included == ["SKILL.md", "references/review-rubric.md"]
    assert "references/frontend-review.md" in bundle.skipped


def test_the_shipped_library_carries_the_checks_a_week_of_declines_taught():
    root = Path(__file__).resolve().parents[2] / "code-review"

    checks = (root / "references" / "rule-verification.md").read_text(encoding="utf-8")
    assert "The change's own contract decides first" in checks
    assert "The mechanism you call missing" in checks
    assert "Semantics at the pinned version" in checks
    assert "A comment that asks is not a finding" in checks

    entry = (root / "SKILL.md").read_text(encoding="utf-8")
    assert "The contract decides first" in entry
    assert "A question is not a finding" in entry

def test_a_module_hint_outranks_a_language_hint(tmp_path):
    root = tmp_path
    (root / "SKILL.md").write_text("# Entry", encoding="utf-8")
    references = root / "references"
    references.mkdir()
    (references / "ruby-and-rails-review.md").write_text("ruby rules", encoding="utf-8")
    (references / "workflow-engine-review.md").write_text("workflow rules", encoding="utf-8")

    bundle = skill_loader.load_bundle(
        hints={"ruby", "rails", "backend", "workflow"}, max_chars=10_000, root=root
    )

    assert bundle.included.index("references/workflow-engine-review.md") < bundle.included.index(
        "references/ruby-and-rails-review.md"
    )


def test_the_contract_share_is_cumulative_so_a_domain_file_still_ships(tmp_path):
    root = tmp_path
    (root / "SKILL.md").write_text("# Entry", encoding="utf-8")
    references = root / "references"
    references.mkdir()
    for name in ("review-rubric", "rule-verification", "github-review-posting"):
        (references / f"{name}.md").write_text("contract rule. " * 40, encoding="utf-8")
    (references / "workflow-engine-review.md").write_text("workflow rule. " * 10, encoding="utf-8")

    bundle = skill_loader.load_bundle(hints={"workflow", "ruby"}, max_chars=1_600, root=root)

    assert "references/workflow-engine-review.md" in bundle.included
    assert "references/github-review-posting.md" in bundle.skipped


def test_a_stack_router_larger_than_the_room_left_ships_truncated(tmp_path):
    """`frontend-review.md` is 40,609 bytes: it could never fit beside the contract, so a React change
    shipped without the file that says how this repository writes a React claim (phase 81)."""
    root = tmp_path
    (root / "SKILL.md").write_text("# Entry", encoding="utf-8")
    references = root / "references"
    references.mkdir()
    (references / "rule-verification.md").write_text("contract. " * 300, encoding="utf-8")
    (references / "frontend-review.md").write_text(
        "frontend rule one.\n" + "more frontend rules.\n" * 800, encoding="utf-8"
    )

    bundle = skill_loader.load_bundle(hints={"frontend", "react"}, max_chars=8_000, root=root)

    assert "references/frontend-review.md" in bundle.included
    assert "frontend rule one." in bundle.text
    assert "truncated to fit the prompt budget" in bundle.text


def test_a_router_is_skipped_rather_than_shipped_as_a_fragment(tmp_path):
    root = tmp_path
    (root / "SKILL.md").write_text("# Entry", encoding="utf-8")
    references = root / "references"
    references.mkdir()
    (references / "rule-verification.md").write_text("contract. " * 300, encoding="utf-8")
    (references / "frontend-review.md").write_text("frontend rule. " * 800, encoding="utf-8")

    bundle = skill_loader.load_bundle(hints={"frontend", "react"}, max_chars=4_000, root=root)

    assert "references/frontend-review.md" in bundle.skipped


def test_irrelevant_filler_no_longer_spends_the_budget(tmp_path):
    """The heroFlow bundle spent its leftover room on leave-domain and typed-data files."""
    root = tmp_path
    (root / "SKILL.md").write_text("# Entry", encoding="utf-8")
    references = root / "references"
    references.mkdir()
    (references / "rule-verification.md").write_text("contract. " * 100, encoding="utf-8")
    (references / "heroflow.md").write_text("heroflow rule. " * 40, encoding="utf-8")
    (references / "scenario-coverage.md").write_text("unrelated. " * 20, encoding="utf-8")

    bundle = skill_loader.load_bundle(hints={"heroflow", "frontend"}, max_chars=1_500, root=root)

    assert "references/heroflow.md" in bundle.included
    assert "references/scenario-coverage.md" in bundle.skipped
