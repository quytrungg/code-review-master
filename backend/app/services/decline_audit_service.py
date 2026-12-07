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
    ThreadStatus,
)
from app.services import keys_service, llm_service, prompts, skill_loader, skills_service
from app.services.diff_parser import language_hints
from app.services.llm_service import LLMError

logger = logging.getLogger(__name__)

# One call carries the whole audit: more than this and the prompt crowds out the code it is judging.
MAX_AUDITED = 20
# Findings longer than this are excerpted rather than skipped — the anchor is what matters.
MAX_FINDING_CHARS = 700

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


def declined_threads(source: CodeReview) -> list[ReviewThread]:
    """The findings of `source` that were declined, in a stable order.

    "Declined" is about the exchange, not about the first comment: a finding we published and then
    conceded when the author pushed back *is* a decline, and it is the one worth auditing. What is
    skipped is a finding nobody argued with (published, no reply) and one we are still arguing (a
    published reply came after their pushback).
    """
    collected: list[ReviewThread] = []
    for thread in sorted(source.threads, key=lambda item: (item.file_path, item.line_number)):
        if not _has_inbound(thread) and not thread.dropped:
            continue  # nobody declined it: accepted, or simply not decided yet
        if thread.dropped or _conceded(thread):
            collected.append(thread)
    return collected


def _excerpt(text: str | None, limit: int = MAX_FINDING_CHARS) -> str:
    body = " ".join((text or "").split())
    return body if len(body) <= limit else body[:limit] + " […truncated]"


def _finding_text(thread: ReviewThread) -> str:
    for message in thread.messages:
        if message.role == MessageRole.ASSISTANT and message.content:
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


def _entries(source: CodeReview, paths: set[str]) -> list[dict]:
    entries: list[dict] = []
    for thread in declined_threads(source):
        if thread.file_path not in paths:
            # Outdated: the file is not in the new diff at all, so no model can judge it honestly.
            continue
        entries.append(
            {
                "thread_id": thread.id,
                "file_path": thread.file_path,
                "line_number": thread.line_number,
                "finding": _finding_text(thread),
                "decline_evidence": _decline_evidence(thread),
                # Phase 67: which pass the finding under audit came from.
                "source_turn": int(getattr(source, "turn_number", 1) or 1),
            }
        )
        if len(entries) >= MAX_AUDITED:
            break
    return entries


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

    entries = _entries(source, {file.path for file in files})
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

    system_prompt = prompts.build_discussion_system_prompt(bundle.text)
    user_prompt = prompts.build_decline_audit_prompt(entries)

    try:
        outcome = await llm_service.generate(
            credentials,
            model,
            system_prompt,
            user_prompt,
            json_mode=True,
            purpose=LLMPurpose.VERDICT,
            review_id=review.id,
        )
    except (LLMError, keys_service.KeyError) as exc:
        logger.info("Decline audit call failed for review %s: %s", review.id, exc)
        return None

    document = llm_service.extract_json_document(outcome.text)
    rows = _merge(entries, document)
    if not any(row["outcome"] != OUTCOME_UNCLEAR for row in rows):
        # Every answer unusable: record nothing rather than a list of "unclear" that reads as a result.
        logger.warning("Decline audit for review %s produced no usable assessment", review.id)
        return None
    return json.dumps(rows)
