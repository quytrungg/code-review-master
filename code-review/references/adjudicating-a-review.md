# Checking a review someone else wrote

Use when the operator hands you a review — a maintainer's, a bot's, a pipeline's — and asks what you make
of it: "check this", "is this valid", "what do you think". The deliverable is an adjudication, not a
second review: one verdict per item, evidence at the live head, and the items that have gone stale called
out. Nothing is posted until the operator says so.

## 1. Pin the head the review was written against, then the live head

```
gh pr view N --json headRefOid,state,reviewDecision
gh api repos/OWNER/REPO/issues/comments/<id>
```

A review pasted for checking carries its own timestamp. Between that timestamp and now the author may
have pushed the fix for half of it, so every item is read at the **live** head. Say the head sha in the
answer; a verdict that does not name a revision cannot be re-run.

An item written against an older commit is not wrong — it was true then. Distinguish *wrong* (the claim
does not hold where it points) from *stale* (the claim was true and a later commit fixed it); the second
is a compliment to the author and the first is a correction, and confusing them costs the reply its
credibility.
- **A second pass at a head that has not moved reconciles with the first instead of issuing its own verdict: name which findings survived, which were withdrawn, and why the decision moved, so the author answers one set.**

## 2. Read the cited code, not the cited conclusion

For each numbered item: open the file at the head, read the cited method, and settle it with a command.
The shapes that recur:

- **The item refutes one operand of a real failure.** A finding says "one bad record blanks the whole
  list"; the reply under it refutes a neighbouring line. Check the enclosing `rescue` or loop and say
  whether the class of failure survives even where the instance is fixed.
- **The item describes a contract change nobody announced.** A field that was `null` for a class of
  records now carries a number. That is valid on its own terms even when the new value is better: the
  question is whether a consumer can tell the difference.
- **The item asks for a rule the plan already decided.** Mark it closed and name the decision record and
  the spec that pins it, rather than re-arguing it. A closed item still gets a verdict line; silence
  reads as agreement.
- **The item measures coverage on the wrong fixture.** A query-budget example whose fixture omits the
  branch it claims to measure is a real gap; say which fixture element is missing, because the fix is
  one line of spec and the author cannot see it from the numbers alone.
- **The item asserts a fact about the world rather than the code** — "no sibling pull request is linked",
  "no evidence was captured". These go stale fastest because the world moves, not the diff. Verify them
  against the live repository before repeating them, and correct them explicitly when they no longer
  hold.

- **A re-raised thread is caught before the verdict.** Search the pull request's comments for the item's subject before accepting it (`gh api --paginate .../pulls/N/comments`, filtered on the path or a distinctive string), and where an earlier thread decided it, mark the item settled and quote the reply that settled it rather than re-arguing the point.

Where a reviewer flags an asymmetry as an open question (this value is scaled here and not there), answer
it rather than echoing it: find the writer of the stored value and read which columns sit beside it. A
stored raw amount next to a stored FTE input says scale-at-read, which turns the question into a defect.

## 3. Grade each item, then order the answer

The verdict vocabulary that survives contact with an author:

| Verdict | When |
|---|---|
| valid | still true at the live head, with the consequence named |
| partial | the instance is fixed, the class is not — say which half survives |
| stale | fixed by a later commit; name the commit |
| low value | a real observation with no demonstrated consequence, or already memoised/cheap |
| wrong | the claim does not hold where it points; show the line |

Group by verdict, not by the reviewer's numbering — the operator wants the actionable set first. Keep the
reviewer's item numbers beside each verdict so they can answer his comment without translating.

Two standing rules from the review contract apply unchanged: anything a CI job decides is not a finding,
and a naming, formatting, cop or type observation is not a finding.

A decline carries the same evidentiary bar as a finding. It names the code or behaviour that makes the claim
impossible — the line that already handles the case, the test that proves the intent, the contract that
allows it, the recorded decision that chose it. A decline resting on task attribution ("belongs to another
task", "not decided here") or on who raised the item settles nothing, and the item stays open until code or
a recorded decision answers it.

## 4. Answer in the operator's shape, then offer the post

Lead with the head sha and the count per verdict. Then one compact block per item: the claim in the
reviewer's own framing, the evidence as `path:line` with the expression quoted, and one clause of
consequence. Close with the process corrections (a stale world-fact, an evidence gap that a console run
now fills) and the one question that decides whether you post.

Do not offer to post a review yourself. The natural follow-up is a reply on the reviewer's comment
carrying the same verdicts, because the reviewer can then act item by item; say that and wait.
