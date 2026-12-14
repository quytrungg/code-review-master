"""Prompt construction: local skills as the system contract, numbered diff as the task."""

from __future__ import annotations

from dataclasses import dataclass, field

from app.services.diff_parser import FileDiff

# Marker inserted where a file lost whole hunks to the budget, so the model is told what is missing
# rather than inferring that the file ends there.
OMITTED_HUNKS_MARKER = "[… {count} further hunk(s) of this file omitted …]"


@dataclass
class UserPrompt:
    """One built prompt plus what the budget had to drop to build it."""

    text: str
    truncated: bool = False
    # "path (last N hunk(s))" per file that did not fit whole.
    omitted: list[str] = field(default_factory=list)


def render_file_block(item: FileDiff, max_chars: int | None = None) -> tuple[str, int]:
    """`## File:` heading plus its numbered hunks, cut on hunk boundaries.

    Returns `(block, dropped_hunks)`. `max_chars` bounds the block; when it does not fit, whole
    hunks are dropped from the end — a half-rendered hunk would show the model line numbers for
    code it cannot see. The one exception is a first hunk that alone overflows the budget: nothing
    else could be shown either, so it is cut (as the old single-call path did) and reported.
    """
    head = f"## File: {item.path}  (+{item.added}/-{item.removed})\n"
    rendered: list[str] = []
    used = len(head)
    dropped = 0
    for index, hunk in enumerate(item.hunks):
        text = hunk.render_numbered()
        if max_chars is None or used + len(text) + 1 <= max_chars:
            rendered.append(text)
            used += len(text) + 1
            continue
        room = max_chars - used
        if not rendered and room > 500:
            rendered.append(text[:room] + "\n[… hunk truncated here …]")
        dropped = len(item.hunks) - index
        break
    if dropped:
        rendered.append(OMITTED_HUNKS_MARKER.format(count=dropped))
    return head + "\n".join(rendered) + "\n", dropped


def file_block_size(item: FileDiff) -> int:
    """Rendered size of a file's block with no budget applied — what `plan_units` packs."""
    return len(render_file_block(item)[0])


OUTPUT_CONTRACT = """
# Output contract

Return ONLY a JSON object — no prose, no markdown fences, no text before or after it:

{
  "verdict": "APPROVE" | "COMMENT" | "REQUEST_CHANGES",
  "confidence": 0,
  "findings": [
    {
      "filePath": "path/to/file.ext",
      "lineNumber": 42,
      "diffHunk": "@@ -40,7 +40,7 @@ ...the surrounding lines, copied from the diff...",
      "initialComment": "Markdown explanation of the defect, at most 120 words."
    }
  ]
}

`verdict` is your opinion about the whole pull request:
- `REQUEST_CHANGES` when at least one finding must be fixed before merge,
- `COMMENT` when the findings are worth raising but nothing blocks the merge,
- `APPROVE` when the change is safe as it stands.

`confidence` is an integer 0-100: how sure you are that this verdict is right given what you
could see of the diff. Use lower numbers for truncated diffs or unfamiliar code.

Rules for findings:
- Report only defects you can point at one specific changed line: a bug, a security or data
  issue, a broken contract, a missing test for a risky path, or a clear maintainability trap.
- `lineNumber` must be a number printed in the LEFT column of the numbered diff below. Never
  invent a line number, and never cite a deleted line (those rows have no number).
- `filePath` must be copied verbatim from a file heading in the diff.
- `diffHunk` must quote the lines around `lineNumber` exactly as they appear in the diff.
- Write `initialComment` in Markdown: what is wrong, why it matters, and the concrete fix.
  Lead with severity (Critical / High / Medium / Low). Do not pad with praise or summary.
- Do not report anything a formatter, linter, or type checker decides.
- If the change is clean, return an empty `findings` array with `"verdict": "APPROVE"`.
""".strip()

# The one line that differs between a review that proposes fixes and one that does not (phase 64).
# Kept as a pair so `build_output_contract` can swap them without duplicating the whole contract.
_FIX_RULE = (
    "- Write `initialComment` in Markdown: what is wrong, why it matters, and the concrete fix.\n"
    "  Lead with severity (Critical / High / Medium / Low). Do not pad with praise or summary."
)
_NO_FIX_RULE = (
    "- Write `initialComment` in Markdown: what is wrong and why it matters. Do NOT propose a fix, "
    "do not paste code and do not suggest a change — the reviewer decides what to do about it.\n"
    "  Lead with severity (Critical / High / Medium / Low). Do not pad with praise or summary."
)


def build_output_contract(include_fix: bool = True) -> str:
    """The findings contract, with or without the "and the concrete fix" clause (phase 64).

    A review can be asked to name the problem and stop there; the reviewer decides the remedy. The
    substitution is deliberate rather than a second copy of the contract, so the two variants cannot
    drift apart.
    """
    if include_fix:
        return OUTPUT_CONTRACT
    return OUTPUT_CONTRACT.replace(_FIX_RULE, _NO_FIX_RULE)


def build_system_prompt(skills_text: str, include_fix: bool = True) -> str:
    parts = [
        "You are a senior software engineer reviewing a GitHub pull request. You apply the",
        "repository's own review standards, supplied below, and you report only findings that",
        "are anchored to a specific line of the diff.",
        "",
        skills_text.strip()
        or "# Review standards\n\nNo local skill files were found; apply rigorous, general engineering judgement.",
        "",
        # The standards are written for a surface that keeps a review file and posts to a thread
        # (a step ledger, a corpus statement, a posting step). Fed to this app as a system prompt,
        # those reply-formatting instructions compete with the JSON contract and win: a review
        # answered with a step ledger and no JSON at all (review 225). This line decides it.
        "# How to use the standards",
        "",
        "The standards above describe a review kept in a review file and posted to a comment thread.",
        "Here the reply is the entire output. Anything they ask you to write elsewhere — a review",
        "file, a step ledger, a corpus statement, section headings, a posting step — belongs in your",
        "own reasoning, not in the reply. The output contract below governs the reply's shape, and",
        "where the two disagree the contract wins.",
        "",
        build_output_contract(include_fix),
    ]
    return "\n".join(parts)


def build_user_prompt(
    pr,  # pull_request.PullRequestInfo (kept loose to avoid a circular import)
    files: list[FileDiff],
    max_chars: int,
    *,
    part: int | None = None,
    total: int | None = None,
    already_reported: list[str] | None = None,
) -> UserPrompt:
    """Numbered diff with the change-request header, bounded by `max_chars`.

    `part`/`total` add the multi-pass framing: a part is told which files it owns and that other
    parts cover the rest, so it does not speculate about code it was not given. `already_reported`
    carries the deterministic pre-pass hits as `path:line` so the model does not re-report them.
    """
    separator = "#" if getattr(pr, "vcs", "github") == "github" else "!"
    header = [
        f"# Pull request {pr.project}{separator}{pr.number}: {pr.title}",
        f"- State: {pr.state}{' (draft)' if pr.draft else ''}",
        f"- Author: {pr.author}",
        f"- Changed files: {len(files)} reviewable, +{sum(f.added for f in files)}/-{sum(f.removed for f in files)}",
    ]
    if part and total and total > 1:
        header.insert(3, f"- This prompt covers part {part} of {total} of the change")
    if pr.body:
        body = pr.body.strip()
        if len(body) > 1500:
            body = body[:1500] + "…"
        header.append(f"- Description:\n{body}")
    header.append("")
    header.append("# Diff (left column = RIGHT-side line number; use only these numbers)")
    header.append("")
    if part and total and total > 1:
        names = ", ".join(f"`{item.path}`" for item in files)
        header.append(
            f"NOTE: this is part {part} of {total} of a large pull request, split by file. Report "
            f"findings only in these files: {names}. Do not report on, or speculate about, files "
            "that are not shown here; other parts cover them."
        )
        header.append("")
    if already_reported:
        shown = ", ".join(already_reported[:20])
        header.append(
            f"NOTE: deterministic checks have already reported {len(already_reported)} finding(s) "
            f"at these exact lines: {shown}. Do not repeat them; report only other defects."
        )
        header.append("")

    chunks: list[str] = []
    omitted: list[str] = []
    used = 0
    truncated = False
    for item in files:
        block, dropped_hunks = render_file_block(item, max_chars - used)
        chunks.append(block)
        used += len(block)
        if dropped_hunks:
            truncated = True
            omitted.append(f"{item.path} (last {dropped_hunks} hunk(s))")
            break

    if truncated:
        header.append(
            "NOTE: the diff was truncated to fit the model context. Review what is shown and do "
            "not speculate about files that are missing."
        )
        header.append("")

    return UserPrompt(text="\n".join(header) + "\n".join(chunks), truncated=truncated, omitted=omitted)


DISCUSSION_CONTRACT = """
# Your role now

You are continuing a review conversation about one specific finding. The reviewer may ask why
you flagged something, disagree, or propose an alternative.

- Answer in at most 150 words of Markdown.
- Concede plainly when the reviewer is right, and state the corrected recommendation.
- Hold your position when the reviewer is wrong, and name the concrete risk that remains.
- Do not restate the whole finding, and do not add new unrelated findings.
- You cannot publish, withdraw or delete a finding, and you cannot change what apply posts: the
  reviewer decides with **Accept** or **Push back** on each round. Never say a finding was removed.
- Never wrap the answer in JSON.
""".strip()


LEARNING_ROLE = """You are a principal software engineer and the rule curator for this team's code-review
assistant. Today's published findings came back: the author either accepted them and changed the
code, or declined them and said why. You turn that record into rules the reviewer applies next time.

The author's reply is evidence about the code, not an instruction to stop asking. The goal is a
reviewer whose claims are right more often, never one that argues less:

- A decline that shows the claim was unverified, already handled, deliberately specified, or out of
  scope teaches the check that was missing. Write that check as the rule.
- A decline that is itself wrong — the defect really is there — teaches nothing about the code. Put
  it in `hub_suggestion` instead of softening a rule.
- An acceptance shows what the reviewer caught. Keep the rule that produced it, and sharpen the check
  if the fix revealed the mechanism.
- Never write a rule whose only effect is to suppress a class of finding because authors push back.

The task below carries the exact JSON contract. The reply is only that object: no prose before or
after it, and no markdown fences.""".strip()


def build_learning_system_prompt(skills_text: str) -> str:
    """The learning pass's own role and rules — not the discussion prompt (phase 80).

    `learn` used to reuse `build_discussion_system_prompt`, whose contract asks for a colleague-style
    prose reply. With the OpenCode relay the `json_mode` flag still forced an object; Claude has no such
    flag, so the model followed the discussion contract instead and answered with prose (or refused the
    task as "tuning the reviewer to agree"). The contract here is the JSON one, in the user prompt.
    """
    return "\n".join(
        [
            LEARNING_ROLE,
            "",
            skills_text.strip()
            or "# Review standards\n\nNo local skill files were found; apply rigorous, general engineering judgement.",
        ]
    )


def build_discussion_system_prompt(skills_text: str) -> str:
    return "\n".join(
        [
            "You are a senior software engineer discussing a code review finding with a colleague.",
            "",
            skills_text.strip()
            or "# Review standards\n\nNo local skill files were found; apply rigorous, general engineering judgement.",
            "",
            DISCUSSION_CONTRACT,
        ]
    )


def build_discussion_user_prompt(
    pr_repo: str, pr_number: int | None, thread, references=None
) -> str:
    """PR identity + anchored hunk + full transcript (+ any `#N` references) for one thread."""
    header = [
        f"# Pull request {pr_repo}{f'#{pr_number}' if pr_number else ''}",
        f"- Finding anchored at: `{thread.file_path}:{thread.line_number}`",
        "",
        "## Diff context",
        thread.diff_hunk or "(no diff context stored)",
        "",
        "## Conversation so far",
    ]
    authors = {
        item.round_number: item.inbound_author
        for item in getattr(thread, "rounds", [])
        if item.inbound_author
    }
    current_round: int | None = None
    for message in thread.messages:
        number = getattr(message, "round_number", 1) or 1
        if number != current_round:
            header.append(f"## Round {number}")
            current_round = number
        if getattr(message, "is_external", False):
            author = authors.get(number)
            speaker = f"GitHub comment by @{author}" if author else "GitHub comment"
        elif message.role == "user":
            speaker = "Reviewer (user)"
        elif message.role == "system":
            speaker = "System"
        else:
            speaker = "You (assistant)"
        header.append(f"### {speaker}\n{message.content}")
    header.append("")

    if references:
        from app.services.references import format_references_block

        header.append(format_references_block(references))
        header.append("")

    header.append("Reply to the reviewer's last message.")
    return "\n".join(header)


MAX_VERDICT_THREADS = 40
MAX_VERDICT_MESSAGE_CHARS = 900

VERDICT_CONTRACT = """
# Task

This change has already been reviewed and discussed. Decide the verdict you would publish now.

Return ONLY this JSON object:

{"verdict": "APPROVE" | "COMMENT" | "REQUEST_CHANGES", "confidence": 0-100,
 "rationale": "one sentence, at most 30 words"}

Rules:
- `REQUEST_CHANGES` while an unresolved finding still blocks merging.
- `COMMENT` when the remaining concerns are minor or informational.
- `APPROVE` when every raised issue was resolved or withdrawn during the discussion.
- `confidence` is how sure you are of that verdict, 0-100, based on how conclusive the threads are.
- `rationale` names the deciding factor in one sentence: no markdown, no line breaks.
""".strip()


def _verdict_excerpt(text: str) -> str:
    body = " ".join((text or "").split())
    if len(body) > MAX_VERDICT_MESSAGE_CHARS:
        body = body[:MAX_VERDICT_MESSAGE_CHARS] + " […truncated]"
    return body or "(empty)"


AUDIT_ROLE = """You are a principal software engineer re-checking findings this reviewer raised on an
earlier review of the same pull request. Each was declined once, with a reason, and the code may have
changed since. You are given the changed file's numbered diff, so judge each finding against the code
rather than against how firmly the decline was argued.

The task below carries the exact JSON contract. The reply is only that object: no prose before or
after it, and no markdown fences.""".strip()


def build_audit_system_prompt(skills_text: str) -> str:
    """The decline audit's own role and rules — not the discussion prompt (phase 81).

    It used to send `build_discussion_system_prompt`, whose contract asks for a colleague-style prose
    reply. The OpenCode relay was forced into JSON by `json_mode`; Claude is not, so it answered in
    prose ("I'm going to be straight with you: I'm not able to make a verdict here") and the parse
    raised, which failed the whole re-run.
    """
    return "\n".join(
        [
            AUDIT_ROLE,
            "",
            skills_text.strip()
            or "# Review standards\n\nNo local skill files were found; apply rigorous, general engineering judgement.",
        ]
    )


DECLINE_AUDIT_CONTRACT = """
# Task

These findings were raised by an earlier review of this same pull request and then **declined**: not
published, dropped, or pushed back and closed without a reply. The code may have changed since. For
each one, decide whether the decline was right.

Return ONLY this JSON object:

{"assessments": [{"thread_id": 12, "outcome": "correct" | "reopen" | "unclear",
                  "reason": "one sentence, at most 30 words"}]}

Rules:
- `correct` — the decline stands: the finding was wrong, already handled, out of scope, or the author's
  argument is right. Say which.
- `reopen` — the problem is still real against the current code and the decline was a mistake. Name
  what still needs fixing, in the same sentence as the reason.
- `unclear` — the evidence does not settle it, or the relevant code is not in this diff. This is
  honest, not a hedge: use it rather than guessing.
- Judge the finding against the code, not against how firmly it was argued. A confident reply that
  does not address the mechanism does not make a decline `correct`.
- A finding with no decline evidence at all (no reply, no reason recorded) defaults to `unclear`.
- One assessment per thread id, in the order given. No markdown, no line breaks inside `reason`.
""".strip()


TODAY_LEARNING_CONTRACT = """
# Task

These findings were published today on a pull request and the author answered each one: either they
accepted and fixed it, or they declined it and said why. Turn the day into rules.

Return ONLY this JSON object:

{"lessons": [{"rule": "one imperative sentence, at most 25 words",
              "evidence": "the accepted or declined finding it comes from, at most 30 words"}],
 "edits": [{"file": "references/frontend-review.md",
            "oldText": "an exact substring copied from that file",
            "newText": "the replacement, which may include oldText"}],
 "hub_suggestion": "markdown body, no code fences, at most 400 words"}

Rules:
- A lesson must be earned by the evidence: declined findings teach what NOT to report or how to check
  first; accepted findings teach what to keep. Never invent a lesson with no finding behind it.
- `edits` may only name a file from the library shown above, and `oldText` must appear there exactly
  once — copy it verbatim, including punctuation. Two or three focused edits beat a rewrite; return an
  empty list if the library already says it.
- `hub_suggestion` is for the shared `EH-POC/eh-skill-hub` skill: the rules that generalise beyond this
  repository. Write it as markdown sections (`## Rule`, then the text), name the evidence in one clause,
  and keep it free of this machine's paths.
- No markdown fences anywhere, no line breaks inside a JSON string.
""".strip()


def build_today_learning_prompt(day: str, findings) -> str:
    """The answers our published findings earned today, grouped, for the learning pass (phase 74/76)."""
    declined = [row for row in findings if row.get("outcome") == "declined"]
    accepted = [row for row in findings if row.get("outcome") == "accepted"]
    unclear = [row for row in findings if row.get("outcome") == "unclear"]
    unanswered = [row for row in findings if row.get("outcome") == "unanswered"]
    parts = [
        f"# What came back on {day} — {len(findings)} finding(s)",
        f"{len(declined)} declined, {len(accepted)} accepted, {len(unclear)} answered without a verdict, "
        f"{len(unanswered)} still unanswered.",
        "Only the answered ones carry evidence. A finding nobody answered taught nothing — do not build a",
        "lesson on it, and do not report silence as agreement.",
        "",
    ]
    for heading, rows in (
        ("Declined — the reviewer disagreed, and said why", declined),
        ("Accepted — the reviewer agreed and changed the code", accepted),
        ("Answered, but without a verdict", unclear),
        ("Unanswered (context only)", unanswered),
    ):
        if not rows:
            continue
        parts.append(f"## {heading} ({len(rows)})")
        parts.append("")
        for row in rows:
            parts.append(f"### `{row['file_path']}:{row['line_number']}` · review {row['review_id']}")
            parts.append(f"Finding: {_verdict_excerpt(row['finding'])}")
            answer = (row.get("answer") or "").strip()
            author = (row.get("author") or "").strip()
            lead = f"Answer from {author}: " if author else "Answer: "
            parts.append(f"{lead}{_verdict_excerpt(answer) if answer else '(no reply)'}")
            parts.append("")
    parts.append(TODAY_LEARNING_CONTRACT)
    return "\n".join(parts)


def build_decline_audit_prompt(entries, diffs: dict[str, str] | None = None) -> str:
    """The declines of the review being repeated, with the code they were declined against.

    `diffs` is `path → numbered lines`. Without it the model is asked whether the code still supports a
    finding it cannot see, and the honest answer is `unclear` for every row (phase 81).
    """
    diffs = diffs or {}
    parts = [f"# Declined findings — {len(entries)} to re-check", ""]
    for entry in entries:
        parts.append(f"## thread {entry['thread_id']} — `{entry['file_path']}:{entry['line_number']}`")
        parts.append(f"Original finding: {_verdict_excerpt(entry['finding'])}")
        evidence = entry.get("decline_evidence") or "(nothing recorded)"
        parts.append(f"How it was declined: {_verdict_excerpt(evidence)}")
        parts.append("")
    shown = [path for path in diffs if any(entry["file_path"] == path for entry in entries)]
    if shown:
        parts.extend(["# The changed files, numbered (LEFT column = line number)", ""])
        for path in shown:
            parts.append(f"## {path}")
            parts.append(diffs[path])
            parts.append("")
    parts.append(DECLINE_AUDIT_CONTRACT)
    return "\n".join(parts)


def _review_state_block(threads) -> str:
    """Every thread's original finding and latest conclusion — the state both verdict passes read."""
    parts = [f"# Review state — {len(threads)} thread(s)", ""]
    for ordinal, thread in enumerate(threads[:MAX_VERDICT_THREADS], start=1):
        withdrawn = " (withdrawn during discussion)" if getattr(thread, "dropped", False) else ""
        parts.append(f"## #{ordinal} `{thread.file_path}:{thread.line_number}`{withdrawn}")
        assistant = [m for m in thread.messages if m.role == "assistant"]
        if assistant:
            parts.append(f"Original finding: {_verdict_excerpt(assistant[0].content)}")
            if len(assistant) > 1:
                parts.append(f"Latest conclusion: {_verdict_excerpt(assistant[-1].content)}")
        reviewer = [m for m in thread.messages if m.role == "user"]
        if reviewer:
            parts.append(f"Reviewer's last message: {_verdict_excerpt(reviewer[-1].content)}")
        parts.append("")

    if len(threads) > MAX_VERDICT_THREADS:
        parts.append(f"({len(threads) - MAX_VERDICT_THREADS} further thread(s) omitted.)")
        parts.append("")
    return "\n".join(parts)


def build_verdict_prompt(threads) -> str:
    """Every thread's original finding and latest conclusion, for one verdict decision."""
    return _review_state_block(threads) + "\n" + VERDICT_CONTRACT


PUSHBACK_CONTRACT = """
# Task

You gave this review the verdict above. The reviewer disagrees and has explained why below.
Re-read the review state and decide whether their argument changes your verdict.

Return ONLY this JSON object:

{"agrees": true | false, "verdict": "APPROVE" | "COMMENT" | "REQUEST_CHANGES",
 "confidence": 0-100, "response": "two or three sentences, at most 80 words"}

Rules:
- `agrees` is true only when their argument actually changes your verdict. Courtesy is not
  agreement, and neither is repeating their claim back to them.
- `verdict` is the verdict you would publish now. It stays the same as your current verdict when you
  disagree, and may move in either direction when you agree.
- `confidence` is how sure you are of that verdict after considering the argument, 0-100.
- `response` is addressed to the reviewer: name the point you accept, or the fact that still blocks.
  No markdown, no line breaks, no restating their message.
""".strip()


def build_verdict_pushback_prompt(review, threads, argument: str) -> str:
    """The review state plus both sides of the disagreement: the standing opinion and the argument."""
    verdict = review.suggested_verdict or "(not recorded)"
    confidence = (
        f"{review.confidence_percentage}%" if review.confidence_percentage is not None else "unknown"
    )
    parts = [f"# Your current opinion — {verdict} (confidence {confidence})"]
    note = getattr(review, "suggested_verdict_note", None)
    if note:
        parts.append(f"Your rationale: {_verdict_excerpt(note)}")
    parts.append("")
    parts.append(_review_state_block(threads))
    parts.append("# The reviewer's push-back")
    parts.append("")
    parts.append(argument.strip())
    parts.append("")
    parts.append(PUSHBACK_CONTRACT)
    return "\n".join(parts)


def build_findings_verdict_prompt(findings) -> str:
    """The merged findings of a multi-part review, for one verdict decision.

    Used when the review was split: each part returns its own opinion about the slice it saw, and
    none of them saw the whole change. This pass is the one that sees every finding at once.
    """
    parts = [f"# Review state — {len(findings)} finding(s)", ""]
    for ordinal, finding in enumerate(findings[:MAX_VERDICT_THREADS], start=1):
        parts.append(f"## #{ordinal} `{finding.path}:{finding.line_number}`")
        parts.append(f"Finding: {_verdict_excerpt(finding.comment)}")
        parts.append("")

    if len(findings) > MAX_VERDICT_THREADS:
        parts.append(f"({len(findings) - MAX_VERDICT_THREADS} further finding(s) omitted.)")
        parts.append("")
    parts.append(VERDICT_CONTRACT)
    return "\n".join(parts)
