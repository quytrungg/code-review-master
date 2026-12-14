"""Re-check the declines of the review a re-run repeats (phase 66).

A second pass that says "here are the findings again" is not evidence: the interesting question is
whether the findings the *first* pass was talked out of were actually wrong. This service collects
only those — never a published one, never one whose file is gone from the new diff — and asks the
model one question per finding: was that decline right?

It is advisory by construction: the answer is stored as JSON on the review and shown as a card. No
thread is created, nothing is published, and a failed call leaves `decline_audit` NULL with the review
still usable.
"""

from __future__ import annotations

import json
import logging

from sqlalchemy.orm import Session

from app.models.llm_call import LLMPurpose
from app.models.review import (
    CodeReview,
    MessageRole,
    ReviewThread,
    RoundStatus,
    ThreadOrigin,
    ThreadStatus,
)
from app.services import keys_service, llm_service, prompts, skill_loader, skills_service
from app.services.diff_parser import language_hints
from app.services.llm_service import LLMError

logger = logging.getLogger(__name__)

# One call carries this many findings: the prompt stays a fraction of the budget, and a PR with more
# declines than this is audited in several calls rather than capped (phase 72).
AUDIT_BATCH = 20
# A ceiling that only exists so a pathological PR cannot spend without limit; it is a guard, not a
# design limit, and the log says when it bites.
MAX_AUDITED = 200
# Findings longer than this are excerpted rather than skipped — the anchor is what matters.
MAX_FINDING_CHARS = 700
# One changed file's numbered lines, per audited entry. A large diff must not crowd out the contract,
# and 8,000 characters is the hunk window these findings are anchored to.
AUDIT_FILE_MAX_CHARS = 8_000

OUTCOME_CORRECT = "correct"
OUTCOME_REOPEN = "reopen"
OUTCOME_UNCLEAR = "unclear"
OUTCOMES = (OUTCOME_CORRECT, OUTCOME_REOPEN, OUTCOME_UNCLEAR)


def _has_inbound(thread: ReviewThread) -> bool:
    """Did the author ever come back on this finding?"""
    if any(message.role == MessageRole.USER for message in thread.messages):
        return True
    return any(round_row.inbound_body for round_row in thread.rounds)


def _last_round(thread: ReviewThread):
    return max(thread.rounds, key=lambda item: item.round_number) if thread.rounds else None


def _conceded(thread: ReviewThread) -> bool:
    """The last exchange is their decline and we answered with nothing — or the thread resolved."""
    last = _last_round(thread)
    if last is not None and last.inbound_body and last.status == RoundStatus.RESOLVED_NO_REPLY:
        return True
    return thread.thread_status == ThreadStatus.RESOLVED and _has_inbound(thread)


def evidence_from_imports(review: CodeReview) -> dict[int, str]:
    """Author replies the *new* review just imported, keyed by root comment id (phase 71).

    A published finding lives on the pull request, and its decline is a reply there. The parent review
    only knows that reply if somebody synced it; the re-run imported the whole conversation a moment
    ago, so its own import is the better record. A thread whose last external message is not from the
    comment's author is a finding we never answered — a decline.
    """
    evidence: dict[int, str] = {}
    for thread in review.threads:
        root = getattr(thread, "github_root_comment_id", None)
        if not root:
            continue
        author = getattr(thread, "original_author", None) or ""
        external = [message for message in thread.messages if getattr(message, "is_external", False)]
        if not external:
            continue
        last = external[-1]
        if (last.author or "") != author:
            evidence[int(root)] = last.content or ""
    return evidence


def _candidates(source: CodeReview, review: CodeReview) -> list[ReviewThread]:
    """Threads worth considering: the source's own, plus prior turns this review imported (phase 71)."""
    rows: list[ReviewThread] = list(source.threads)
    for thread in review.threads:
        if getattr(thread, "origin", None) != ThreadOrigin.PRIOR_REVIEW:
            continue
        if getattr(thread, "source_review_id", None) == source.id:
            continue
        rows.append(thread)
    return rows


def declined_threads(
    source: CodeReview, evidence: dict[int, str] | None = None
) -> list[ReviewThread]:
    """The findings of `source` that were declined, in a stable order.

    A finding counts as declined when:
    - the operator dropped it;
    - the author pushed back and it closed with no reply (or resolved after their reply);
    - the comment on the pull request has an author reply we never answered — `evidence`, keyed by root
      comment id, which is how a decline the source never synced is still audited.

    Skipped: a finding nobody argued with, and one we answered after their pushback.
    """
    evidence = evidence or {}
    collected: list[ReviewThread] = []
    for thread in sorted(source.threads, key=lambda item: (item.file_path, item.line_number)):
        root = getattr(thread, "github_root_comment_id", None)
        if thread.dropped or _conceded(thread):
            collected.append(thread)
        elif root and int(root) in evidence:
            collected.append(thread)
    return collected


def _excerpt(text: str | None, limit: int = MAX_FINDING_CHARS) -> str:
    body = " ".join((text or "").split())
    return body if len(body) <= limit else body[:limit] + " […truncated]"


def _finding_text(thread: ReviewThread) -> str:
    for message in thread.messages:
        if message.role == MessageRole.ASSISTANT and message.content:
            return _excerpt(message.content)
    # A prior-review thread was written by us, so its own text is the finding.
    for message in thread.messages:
        if message.content:
            return _excerpt(message.content)
    return _excerpt(thread.summary)


def _decline_evidence(thread: ReviewThread) -> str:
    """What the decline actually said: the latest inbound reply, else the recorded summary."""
    inbound = [message for message in thread.messages if message.role == MessageRole.USER]
    if inbound:
        return _excerpt(inbound[-1].content)
    for round_row in reversed(thread.rounds):
        if round_row.inbound_body:
            return _excerpt(round_row.inbound_body)
    return _excerpt(thread.summary)


def _entries(
    source: CodeReview,
    review: CodeReview,
    paths: set[str],
    evidence: dict[int, str] | None = None,
) -> list[dict]:
    evidence = evidence or {}
    seen_roots: set[int] = set()
    entries: list[dict] = []
    for thread in _candidates(source, review):
        if thread.file_path not in paths:
            # Outdated: the file is not in the new diff at all, so no model can judge it honestly.
            continue
        root = getattr(thread, "github_root_comment_id", None)
        root_id = int(root) if root else None
        if root_id is not None and root_id in seen_roots:
            continue
        declined = (
            thread.dropped
            or _conceded(thread)
            or (root_id is not None and root_id in evidence)
        )
        if not declined:
            continue
        if root_id is not None:
            seen_roots.add(root_id)
        entries.append(
            {
                "thread_id": thread.id,
                "file_path": thread.file_path,
                "line_number": thread.line_number,
                "finding": _finding_text(thread),
                # Prefer what the author actually wrote on the PR over a summary of it.
                "decline_evidence": (
                    _excerpt(evidence.get(root_id))
                    if root_id is not None and root_id in evidence
                    else _decline_evidence(thread)
                ),
                # Phase 67/71: which pass the finding under audit came from.
                "source_turn": int(
                    getattr(thread, "source_turn", None)
                    or getattr(source, "turn_number", 1)
                    or 1
                ),
            }
        )
        if len(entries) >= MAX_AUDITED:
            logger.warning(
                "Decline audit for review %s is capped at %d finding(s); %d declined in total.",
                getattr(review, "id", "?"),
                MAX_AUDITED,
                len(_candidates(source, review)),
            )
            break
    return entries


def _batches(entries: list[dict], size: int) -> list[list[dict]]:
    """Split the audit into prompt-sized calls (phase 72)."""
    return [entries[index : index + size] for index in range(0, len(entries), size)]


def _refresh_threads(db: Session, review: CodeReview) -> None:
    """Make the threads ingest just added visible to `review.threads` (phase 73).

    `execute()` attaches imported threads with `db.add(thread)`; the relationship was already loaded
    (empty) by then, so reading `review.threads` here returned no import and the evidence lookup found
    nothing. Flushing the pending inserts and expiring the collection re-reads both.
    """
    flusher = getattr(db, "flush", None)
    if callable(flusher):
        flusher()
    expirer = getattr(db, "expire", None)
    if callable(expirer):
        expirer(review, ["threads"])


def _merge(entries: list[dict], document) -> list[dict]:
    """Attach the model's outcome to each entry; a missing or unusable answer is `unclear`."""
    answers: dict[int, dict] = {}
    assessments = document.get("assessments") if isinstance(document, dict) else None
    for item in assessments or []:
        if not isinstance(item, dict):
            continue
        raw_id = item.get("thread_id")
        if raw_id is None:
            continue
        try:
            thread_id = int(raw_id)
        except (TypeError, ValueError):
            continue
        outcome = str(item.get("outcome") or "").strip().lower()
        answers[thread_id] = {
            "outcome": outcome if outcome in OUTCOMES else OUTCOME_UNCLEAR,
            "reason": _excerpt(item.get("reason"), 300),
        }

    rows: list[dict] = []
    for entry in entries:
        answer = answers.get(entry["thread_id"]) or {
            "outcome": OUTCOME_UNCLEAR,
            "reason": "The audit returned no assessment for this finding.",
        }
        rows.append({**entry, **answer})
    return rows


async def audit(db: Session, review: CodeReview, *, files) -> str | None:
    """Store the audit for `review` and return the JSON written, or None when there is nothing to say.

    Best-effort: a missing key, an unavailable model or an unreadable answer is logged and returns
    None. The re-run's own findings are unaffected either way.
    """
    parent_id = getattr(review, "parent_review_id", None)
    if not parent_id:
        return None
    source = db.get(CodeReview, parent_id)
    if source is None:
        logger.info("Decline audit skipped: source review %s is gone", parent_id)
        return None

    _refresh_threads(db, review)
    entries = _entries(
        source, review, {file.path for file in files}, evidence_from_imports(review)
    )
    if not entries:
        logger.info("Decline audit for review %s: nothing declined to re-check", review.id)
        return None

    try:
        model = llm_service.parse_model_id(review.model_used or "")
        credentials = await keys_service.credentials_for_provider(db, review.user_id, model.provider)
    except (LLMError, keys_service.KeyError) as exc:
        logger.info("Decline audit skipped for review %s: %s", review.id, exc)
        return None

    try:
        bundle = skill_loader.load_bundle(
            language_hints([entry["file_path"] for entry in entries]),
            root=skills_service.get_foundation(review.skill_foundation).path,
            overlays=skills_service.overlays_for(review),
        )
    except skills_service.SkillError:
        bundle = skill_loader.load_bundle(language_hints([entry["file_path"] for entry in entries]))

    system_prompt = prompts.build_audit_system_prompt(bundle.text)
    # The model can only judge a decline against the code, so the changed files go with the batch. One
    # entry's file is rendered once, capped so a large diff cannot crowd out the contract.
    diffs: dict[str, str] = {}
    for entry in entries:
        path = entry["file_path"]
        if path in diffs:
            continue
        for file in files:
            if file.path == path:
                render = getattr(file, "render_numbered", None)
                if render is None:
                    break
                rendered = render()
                cap = AUDIT_FILE_MAX_CHARS
                diffs[path] = rendered if len(rendered) <= cap else rendered[:cap] + "\n[… truncated …]"
                break

    rows: list[dict] = []
    batches = _batches(entries, AUDIT_BATCH)
    for number, batch in enumerate(batches, start=1):
        try:
            outcome = await llm_service.generate(
                credentials,
                model,
                system_prompt,
                prompts.build_decline_audit_prompt(batch, diffs),
                json_mode=True,
                purpose=LLMPurpose.VERDICT,
                review_id=review.id,
            )
            assessed = llm_service.extract_json_document(outcome.text)
        except (LLMError, keys_service.KeyError) as exc:
            # One batch failing must not throw away the ones already answered, and an unparsable answer
            # is that batch failing — the audit is advisory, the re-run's findings are not (phase 81).
            logger.info(
                "Decline audit batch %d/%d failed for review %s: %s",
                number,
                len(batches),
                review.id,
                exc,
            )
            continue
        rows.extend(_merge(batch, assessed))

    if not rows or not any(row["outcome"] != OUTCOME_UNCLEAR for row in rows):
        # Every answer unusable: record nothing rather than a list of "unclear" that reads as a result.
        logger.warning("Decline audit for review %s produced no usable assessment", review.id)
        return None
    logger.info(
        "Decline audit for review %s: %d finding(s) in %d call(s)", review.id, len(rows), len(batches)
    )
    return json.dumps(rows)
