"""Turn one day of published findings into rules, and a suggestion for the hub (phase 74).

The decline audit answers "was that decline right" for a single review. This answers the day's question:
of everything this account published today, what did the author accept, what did they decline and why,
and what should the library say next time?

Two outputs, deliberately different in kind:

* **local edits** — exact-match replacements applied to the operator's own foundation, so the next
  review uses them immediately;
* **a hub suggestion** — a markdown file for `EH-POC/eh-skill-hub`, written for a human to review. It is
  never committed or pushed from here.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.llm_call import LLMPurpose
from app.core.config import get_settings
from app.models.review import (
    CodeReview,
    MessageRole,
    ReviewThread,
    RoundStatus,
    ThreadOrigin,
    ThreadStatus,
)
from app.services import (
    decline_audit_service,
    keys_service,
    llm_service,
    outcome_service,
    prompts,
    skill_analyzer_service,
    skill_loader,
    skills_service,
)
from app.services.diff_parser import language_hints
from app.services.llm_service import LLMError

logger = logging.getLogger(__name__)

# A day of findings is small; this only stops a pathological history from building a huge prompt. Declines
# sort first, so the cap never drops the lessons that matter.
MAX_FINDINGS = 80
MAX_LESSONS = 8
MAX_EDITS = 5
# Answers keep arriving for days, so the scan reaches back far enough to find them.
WINDOW_DAYS = 7
SUGGESTION_DIR = Path("docs") / "suggestions"


class LearningError(Exception):
    """A refusal the route can show: nothing published, an unknown foundation, a dead model."""

    def __init__(self, detail: str, status_code: int = 422) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code


@dataclass
class TodayLearning:
    day: str
    reviewed: int = 0
    accepted: int = 0
    declined: int = 0
    unanswered: int = 0
    lessons: list[dict] = field(default_factory=list)
    edits: list[dict] = field(default_factory=list)
    verdicts: list[dict] = field(default_factory=list)
    suggestion_path: str | None = None
    warnings: list[str] = field(default_factory=list)


def day_start(now: datetime | None = None) -> datetime:
    """Midnight of the current local day — "same day" means the operator's day, not UTC's."""
    moment = now or datetime.now().astimezone()
    if moment.tzinfo is None:
        moment = moment.astimezone()
    return moment.replace(hour=0, minute=0, second=0, microsecond=0)


def _finding_text(thread: ReviewThread) -> str:
    for message in thread.messages:
        if message.role == MessageRole.ASSISTANT and message.content:
            return " ".join(message.content.split())
    if thread.summary:
        return " ".join(thread.summary.split())
    for message in thread.messages:
        if message.content:
            return " ".join(message.content.split())
    return ""


def _published(thread: ReviewThread) -> bool:
    if thread.thread_status in (ThreadStatus.APPLIED, ThreadStatus.RESOLVED):
        return True
    return any(round_row.status == RoundStatus.PUBLISHED for round_row in thread.rounds)


async def collect(
    db: Session, user_id: int, *, since: datetime | None = None
) -> tuple[list[dict], list[str]]:
    """Everything that came back on our findings today, and the findings nobody answered.

    The day's lessons are the *answers*, wherever the comment was raised: a "Declined. Rows call
    preventDefault…" posted this morning on a comment from last week is today's correction. So the window
    scans the pull requests we have reviewed in the last `WINDOW_DAYS` and keeps the answers that arrived
    today; findings published today with no answer are counted as `unanswered` rather than silently
    promoted to accepted.
    """
    day = since or day_start()
    reviews = list(
        db.scalars(
            select(CodeReview).where(
                CodeReview.user_id == user_id,
                CodeReview.created_at >= day - timedelta(days=WINDOW_DAYS),
            )
        ).all()
    )
    answers, threads, warnings = await outcome_service.collect(db, user_id, reviews, since=day)
    rows: list[dict] = []
    answered_roots: set[int] = set()

    for root, verdict in answers.items():
        thread = threads.get(root)
        if thread is None:
            continue
        finding = _finding_text(thread)
        if not finding:
            continue
        answered_roots.add(root)
        rows.append(
            {
                "root_id": root,
                "review_id": thread.review_id,
                "file_path": thread.file_path,
                "line_number": thread.line_number,
                "finding": finding[:800],
                "outcome": verdict.verdict,
                "answer": verdict.reason[:500],
                "author": verdict.author,
            }
        )

    for review in reviews:
        if review.created_at < day:
            continue
        for thread in sorted(review.threads, key=lambda item: (item.file_path, item.line_number)):
            if thread.origin not in (ThreadOrigin.AI_GENERATED, ThreadOrigin.PRIOR_REVIEW):
                continue
            if not _published(thread):
                continue
            finding = _finding_text(thread)
            if not finding:
                continue
            root = getattr(thread, "github_root_comment_id", None)
            if root and int(root) in answered_roots:
                continue
            if root and int(root) in answers:
                continue
            local = bool(thread.dropped) or decline_audit_service._conceded(thread)
            rows.append(
                {
                    "root_id": int(root) if root else None,
                    "review_id": review.id,
                    "file_path": thread.file_path,
                    "line_number": thread.line_number,
                    "finding": finding[:800],
                    "outcome": "declined" if local else "unanswered",
                    "answer": "Dropped in the app before publishing." if thread.dropped else (
                        "We conceded the point in a later round." if local else ""
                    ),
                    "author": "",
                }
            )

    order = {"declined": 0, "accepted": 1, "unclear": 2, "unanswered": 3}
    rows.sort(key=lambda row: (order.get(row["outcome"], 9), row["file_path"], row["line_number"]))
    return rows, warnings


def _suggestion_file(day: str) -> Path:
    # backend/app/services/this_file.py → repo root is three parents up.
    root = Path(__file__).resolve().parents[3]
    return root / SUGGESTION_DIR / f"eh-skill-hub-code-review-{day}.md"


def _suggestion_markdown(day: str, model_id: str, learning: TodayLearning, body: str) -> str:
    header = [
        f"# eh-skill-hub · code-review — suggestions from {day}",
        "",
        f"Generated by the local reviewer from {learning.reviewed} published finding(s) "
        f"({learning.accepted} accepted, {learning.declined} declined), model `{model_id}`.",
        "Review before changing `skills/code-review`; nothing here was pushed.",
        "",
    ]
    if learning.lessons:
        header.extend(["## Lessons the day produced", ""])
        for lesson in learning.lessons:
            rule = str(lesson.get("rule") or "").strip()
            evidence = str(lesson.get("evidence") or "").strip()
            if rule:
                header.append(f"- **{rule}** — {evidence}" if evidence else f"- {rule}")
        header.append("")
    header.extend(["## Suggested changes", "", body.strip() or "(the model returned no body)", ""])
    return "\n".join(header)


def _validated_edits(foundation_id: str, edits: list) -> tuple[list[dict], list[str]]:
    """Apply each file's edits in memory with the Evolve rules; return `FileChange`-shaped updates."""
    info = skills_service.require_foundation(foundation_id)
    contents = skills_service.read_foundation_files(foundation_id)
    warnings: list[str] = []
    per_file: dict[str, list] = {}
    for edit in edits[:MAX_EDITS]:
        if not isinstance(edit, dict):
            continue
        path = str(edit.get("file") or "").strip()
        if path not in contents:
            warnings.append(f"Edit skipped: '{path}' is not a file in {info.id}.")
            continue
        per_file.setdefault(path, []).append(edit)

    updates: list[dict] = []
    for path, file_edits in per_file.items():
        merged, problem = skill_analyzer_service._apply_edits(contents[path], file_edits)
        if problem:
            warnings.append(f"Edit skipped for {path}: {problem}.")
            continue
        updates.append({"file": path, "content": merged, "edits": len(file_edits)})
    return updates, warnings


async def learn(
    db: Session,
    *,
    user_id: int,
    model_id: str,
    foundation_id: str,
    apply: bool = False,
) -> TodayLearning:
    """Collect today, ask the model, optionally apply the edits, always write the suggestion file."""
    since = day_start()
    day = since.date().isoformat()
    learning = TodayLearning(day=day)

    findings, warnings = await collect(db, user_id, since=since)
    learning.warnings.extend(warnings)
    if not findings:
        raise LearningError("Nothing published today to learn from.", 409)
    learning.reviewed = len(findings)
    learning.accepted = sum(1 for row in findings if row["outcome"] == "accepted")
    learning.declined = sum(1 for row in findings if row["outcome"] == "declined")
    learning.unanswered = sum(1 for row in findings if row["outcome"] == "unanswered")
    learning.verdicts = [
        {
            "file_path": row["file_path"],
            "line_number": row["line_number"],
            "outcome": row["outcome"],
            "answer": row["answer"],
        }
        for row in findings
        if row["outcome"] in ("declined", "accepted") and row["answer"]
    ][:12]
    findings = findings[:MAX_FINDINGS]

    try:
        model = llm_service.parse_model_id(model_id)
        credentials = await keys_service.credentials_for_provider(db, user_id, model.provider)
    except (LLMError, keys_service.KeyError) as exc:
        raise LearningError(str(exc), 422) from exc

    info = skills_service.require_foundation(foundation_id)
    bundle = skill_loader.load_bundle(
        language_hints([row["file_path"] for row in findings]), root=info.path
    )
    # Not the discussion prompt: this pass answers with a JSON document, and Claude has no `json_mode`
    # flag to force that, so the system prompt has to carry the role and the rules (phase 80).
    system_prompt = prompts.build_learning_system_prompt(bundle.text)
    user_prompt = prompts.build_today_learning_prompt(day, findings)

    settings = get_settings()
    # Same output budget and reasoning setting as Evolve: the answer is JSON, and on the OpenCode relay
    # reasoning would otherwise eat the budget before the JSON starts.
    reasoning_effort = (
        settings.llm_evolve_reasoning_effort.strip() or None
        if model.provider == llm_service.OPENCODE
        else None
    )
    try:
        outcome = await llm_service.generate(
            credentials,
            model,
            system_prompt,
            user_prompt,
            json_mode=True,
            purpose=LLMPurpose.EVOLVE,
            review_id=None,
            max_tokens=settings.llm_evolve_max_tokens,
            reasoning_effort=reasoning_effort,
        )
    except (LLMError, keys_service.KeyError) as exc:
        raise LearningError(f"The model call failed: {exc}", 502) from exc

    document = llm_service.extract_json_document(outcome.text)
    if not isinstance(document, dict):
        raise LearningError("The model returned no usable answer; nothing was changed.", 502)

    lessons = [item for item in document.get("lessons") or [] if isinstance(item, dict)]
    learning.lessons = lessons[:MAX_LESSONS]
    raw_edits = [item for item in document.get("edits") or [] if isinstance(item, dict)]
    hub_body = str(document.get("hub_suggestion") or "")

    updates, warnings = _validated_edits(foundation_id, raw_edits)
    learning.warnings.extend(warnings)

    if updates and apply:
        try:
            skills_service.require_writable()
            skills_service.apply_file_changes(
                foundation_id,
                [
                    skills_service.FileChange(
                        # `modify` is what `apply_file_changes` accepts; "update" was refused as an
                        # unknown action, so every learned edit was marked "not applied" (phase 80).
                        file_path=update["file"],
                        action="modify",
                        content=update["content"],
                    )
                    for update in updates
                ],
            )
            learning.edits = [
                {"file": update["file"], "status": "applied"} for update in updates
            ]
        except skills_service.SkillError as exc:
            learning.edits = [
                {"file": update["file"], "status": "not applied"} for update in updates
            ]
            learning.warnings.append(f"Edits were not written: {exc.detail}")
    else:
        learning.edits = [
            {"file": update["file"], "status": "proposed (apply is off)"} for update in updates
        ]

    target = _suggestion_file(day)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            _suggestion_markdown(day, model.id, learning, hub_body), encoding="utf-8"
        )
        learning.suggestion_path = str(target.relative_to(Path(__file__).resolve().parents[3]))
    except ValueError:
        # A suggestion directory outside the repository (a test's tmp_path) is still written; it just
        # has no repository-relative name to report.
        learning.suggestion_path = str(target)
    except OSError as exc:
        learning.warnings.append(f"The suggestion file could not be written: {exc.strerror or exc}.")

    logger.info(
        "Today's learning for user %s: %d finding(s), %d edit(s), suggestion %s",
        user_id,
        learning.reviewed,
        len(learning.edits),
        learning.suggestion_path,
    )
    return learning
