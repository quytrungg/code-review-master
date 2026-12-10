# Auditing a pipeline's own findings and declines

Use when a pull request has been through several review rounds by an automated run — dozens of
threads, most already answered — and the operator wants the findings that were **declined and never
fixed**, rather than another reading of the diff. Also use before approving a branch whose review
history is longer than its diff: the declines are where an unreviewed defect survives.

## 1. Enumerate every thread, not the visible page

```
gh api 'repos/OWNER/REPO/pulls/N/comments?per_page=100&page=1' > c1.json
gh api 'repos/OWNER/REPO/pulls/N/comments?per_page=100&page=2' > c2.json
```

Redirect to files and load them with the language's own parser. Do not pipe the response into a
shell pipeline that feeds `json.loads` on an interpolated string: bodies carry control characters
and the parse fails at a byte offset inside a comment, which reads like a corrupt response rather
than a payload you mishandled. Loop pages until one comes back empty rather than trusting a single
`per_page=100` — a busy pull request passes 100 comments easily, and the newest threads are the ones
on the last page.

A thread is a root comment (`in_reply_to_id` null) plus every comment naming its id. Build that map
first; every later step reads through it.

## 2. Separate who holds what

A review run usually posts its **findings** under the operator's login and keeps the
**dispositions** as replies from a bot account. Two consequences:

- A root comment authored by the operator's account is not your earlier opinion. Read `original_commit_id`
  and the body's shape before attributing it.
- Grepping the bot account for findings returns only the answers, so a search scoped to one login
  silently drops half the material.

## 3. Map threads to rounds by commit, not by title

Titles repeat across rounds and carry no phase marker. Group by the commit the thread was written
against (`original_commit_id`), then order the groups by date; each cluster is one round. Confirm the
boundaries against anything the operator said about which task the head represented, and state the
mapping in the output so a reader can check it.

## 4. Classify each disposition

| Reply shape | Meaning | Use |
|---|---|---|
| "Declined, already fixed: <evidence>" | fixed in a later commit | spot-check one, then exclude |
| "Declined. <reason>" with no code change | genuinely declined | re-verify (step 5) |
| "No change: <line> is no longer in the file" | resolved by the diff | exclude after one read |
| "Accepted" with no follow-up commit | accepted and not done | treat as open |

A decline that answers "already fixed" is not a decline; listing it as ignored makes the whole
report look careless to the author, who can check the commit. Spot-check the claim rather than
believing it — they are usually right, and the one that is wrong is worth the whole audit.

## 5. Re-verify every genuine decline at the head

Three questions, in this order, and a decline survives only if all three pass:

1. **Does the cited code still exist at the head?** Read the anchor. A line the diff has since moved
   or deleted turns the decline into a resolved item.
2. **Does the stated reason hold?** Declines assert facts that a command settles — "the constant is
   referenced by the service" (`git grep <CONST> <sha>`), "the guard already returns there" (read the
   guard), "the spec pins it" (read the example). Run the command. A reason that was true of an
   earlier head and false now is the common case, because the round that fixed a neighbouring finding
   changed the shape underneath the answer.
3. **Does the decline answer the actual failure, or one operand of it?** The expensive decline refutes
   a sub-claim — "`merge!(nil)` cannot happen" — while the enclosing `rescue` keeps the real failure
   mode the finding described. Read the enclosing block, not just the quoted line: a rescue that
   converts one exception into a whole-list blank is the defect, and refuting the operand leaves it
   standing. The same test applies to "we cannot tell X" answers: check whether the code has in fact
   already resolved X at that point.

A decline that cites a plan or operator decision settles **scope**, not consequence. Before accepting
it, check that the consequence got its three artefacts — a spec that would fail without it, a doc line,
and a code comment recording the choice. When all three exist the decline holds and belongs in the
agree-list; when they are missing, the decision was recorded and the consequence was not.

## 6. Bound the ask

Report the declines you re-checked and agree with, with the reason each holds. An operator demand that
reopens decided items gets answered by re-arguing the decision; one that names what it does not dispute
gets answered by fixing the rest. Group the surviving items by severity, quote the decline you are
reopening, and answer it — not the finding it replied to.

## 7. Post it as one artefact

A cross-thread demand is one issue comment, not a review and not a reply per thread: it gates nothing,
which is what makes it usable while a blocking review is already open. Then handle the head moving
under the write:

- Re-read `headRefOid` after drafting. A pipeline pushing a fix mid-write is normal, not exceptional.
- Fetch the compare between the revision you verified against and the live head, and check whether the
delta touches any file your items cite. If it does not, say so in one line and keep the items; if it
does, re-verify those items before posting.
- Patch the comment in place to name both revisions rather than leaving a claim about a head that no
  longer exists. A comment that says "re-checked at X" while the pull request sits at Y is the exact
  staleness this audit exists to catch in other people's declines.

## 8. State the boundary you are not crossing

The round or task a finding came from is history, not a scope boundary: once a branch carries several
rounds, a defect that entered in round one is a defect of the pull request in front of you. Say that
in one sentence so the author cannot answer the audit with "that was a different task".
