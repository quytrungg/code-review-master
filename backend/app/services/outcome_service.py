"""What came back on the comments we published (phase 76).

Every finding we post is answered — usually by the pipeline's own agent, in one word:
`**Accepted.** The menu fit is now measured in a useLayoutEffect…` or `Declined. Rows call
preventDefault on mousedown…`. That reply is the ground truth for the learning pass; without it the
pass can only count what nobody said, and it calls silence "accepted".

The reply is a GitHub review comment, so it is read from the pull request at learn time — never from a
review's import, which was taken *before* we posted and therefore cannot contain the answer.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.review import CodeReview, ReviewThread
from app.services import keys_service, vcs

logger = logging.getLogger(__name__)

# A verdict arrives in the first sentence, sometimes after markdown decoration, and the author
# sometimes labels it first ("Tag colours: accepted."). One short label ending in a colon is
# allowed before the word; anything longer is prose that happens to contain it.
_VERDICT = re.compile(
    r"^[\s>*_#`\-]*\**\s*(?:[^:.\n]{1,40}:\s*)?"
    r"(partially accepted|partly accepted|accepted|declined|rejected)\b[.,;:\s*_—–-]*",
    re.IGNORECASE,
)
MAX_REASON_CHARS = 400


@dataclass(frozen=True)
class Verdict:
    """The answer to one published finding."""

    root_id: int
    verdict: str  # "accepted" | "declined" | "unclear"
    reason: str
    author: str
    at: datetime


def parse_verdict(body: str) -> tuple[str, str]:
    """`("declined", "Rows call preventDefault…")` from `Declined. Rows call …`."""
    text = " ".join((body or "").split())
    match = _VERDICT.match(text)
    if match is None:
        return "unclear", text[:MAX_REASON_CHARS]
    word = match.group(1).lower()
    # `Rejected, no change needed.` is a decline; the author is refusing the finding, not the reply.
    verdict = "declined" if word.startswith(("declin", "reject")) else "accepted"
    return verdict, text[match.end() :].strip()[:MAX_REASON_CHARS]


def _moment(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return None


def responses(
    comments: list[dict], roots: dict[int, tuple[str, int]]
) -> dict[int, Verdict]:
    """Group a PR's comments into `root id → the answer to that finding`.

    `roots` maps our root comment id to `(repo_full_name, pr_number)`, so a reply is only counted when it
    belongs to the pull request that owns the root. The first answer wins: a later "thanks" does not undo
    a decline, and our own follow-ups are skipped by comparing the author with the root's author.
    """
    authors = {row.get("id"): (row.get("user") or {}).get("login") for row in comments}
    owners = set(roots)
    found: dict[int, Verdict] = {}
    for row in comments:
        parent = row.get("in_reply_to_id")
        if not parent or parent not in owners:
            continue
        author = (row.get("user") or {}).get("login") or ""
        if author and author == authors.get(parent):
            continue  # our own reply
        if parent in found:
            continue
        verdict, reason = parse_verdict(row.get("body") or "")
        at = _moment(row.get("created_at") or "")
        found[parent] = Verdict(
            root_id=int(parent),
            verdict=verdict,
            reason=reason,
            author=author,
            at=at or datetime.now(timezone.utc),
        )
    return found


def _pairs(reviews: list[CodeReview]) -> list[tuple[str, str]]:
    """`(vcs, url)` for every distinct pull request, once each."""
    seen: set[tuple[str, int]] = set()
    out: list[tuple[str, str]] = []
    for review in reviews:
        marker = (review.repo_full_name or "", review.pr_number or 0)
        if marker in seen:
            continue
        seen.add(marker)
        out.append((review.vcs, review.pr_url))
    return out


def _roots(
    db: Session, review_ids: list[int]
) -> tuple[dict[int, tuple[str, int]], dict[int, ReviewThread]]:
    """Our published root comment ids, and the thread each one belongs to."""
    mapping: dict[int, tuple[str, int]] = {}
    threads: dict[int, ReviewThread] = {}
    rows = (
        db.query(ReviewThread, CodeReview)
        .join(CodeReview, CodeReview.id == ReviewThread.review_id)
        .filter(ReviewThread.review_id.in_(review_ids), ReviewThread.github_root_comment_id.isnot(None))
        .all()
    )
    for thread, review in rows:
        root = int(thread.github_root_comment_id or 0)
        if not root:
            continue
        mapping[root] = (review.repo_full_name or "", review.pr_number or 0)
        threads.setdefault(root, thread)
    return mapping, threads


async def collect(
    db: Session, user_id: int, reviews: list[CodeReview], *, since: datetime | None = None
) -> tuple[dict[int, Verdict], dict[int, ReviewThread], list[str]]:
    """Every answer to our findings on these reviews' PRs, the threads they belong to, and warnings.

    Reads one comment list per pull request — the cheapest call the provider offers that carries replies
    and their timestamps. A pull request we cannot read is a warning, not a failure: the day still has
    the local evidence.
    """
    if not reviews:
        return {}, {}, []
    roots, threads = _roots(db, [review.id for review in reviews])
    if not roots:
        return {}, threads, []
    # Only pull requests that carry one of our comments are worth a call.
    commented = set(roots.values())
    warnings: list[str] = []
    answers: dict[int, Verdict] = {}
    for vcs_name, url in _pairs(reviews):
        try:
            ref = vcs.parse_pr_url(url)
            if (ref.project, ref.number) not in commented:
                continue
            key = keys_service.version_control_for(db, user_id, ref.vcs or vcs_name)
            if key is None:
                warnings.append(f"{ref.label}: no {vcs_name} credentials, so its answers were not read.")
                continue
            comments = await vcs.fetch_comments(key, ref)
        except (vcs.VCSError, ValueError) as exc:
            message = getattr(exc, "message", str(exc))
            warnings.append(f"{url}: {message}")
            continue
        answers.update(responses(comments, roots))
    if since is not None:
        answers = {root: verdict for root, verdict in answers.items() if verdict.at >= since}
    return answers, threads, warnings
