# Verifying a claim at the reviewed head

Step 4 rules. Each one decides whether a claim survives into the report. Read this file when Step 4 runs, not before.

## The general rule

Call a claim verified only when the check ran against the reviewed head and you can name the command or the file you read. **A claim whose truth turns on what a spec, a mock or a framework does when run is settled by running the named example at the head and quoting its result.** Until it runs, the claim is a question, and the observation that would settle it travels beside the grade. A claim that changes the verdict gets re-read. A reviewer's or bot's severity label is not authoritative when the mechanism differs, so reclassify rather than inherit it: an availability or cost item that arrives labelled as a missing security control is still an availability item.
- **When a finding claims a framework call raises on a value the diff builds, quote the layer that consumes that value before the framework — a helper that stringifies, coerces or wraps it defeats the claim — and run the named example at the head before grading it High.**

## The evidence boundary (what the diff cannot prove)

This pass sees the PR title, the first part of the PR description and the numbered diff hunks. It does not
see the rest of the file, the callee, the base class, the concern, the serializer, the initializer, the
schema, the registry, the sibling test, or the ticket's acceptance criteria. A claim about any of those is
a guess, and the author answers it with a line the reviewer never saw — three declines in four read exactly
this way. So:

- **Provability comes first.** A finding is admissible only when its evidence is in the text you were
  given: the shown hunks, the PR description, or a ticket quoted in it. If the proof lives in code you
  cannot see, do not write the finding. Write nothing, or write one question marked as one.
- **A missing guard, marker, rescue or callback is not a finding** unless the diff shows the value used
  without it and the guarding code is absent from the diff too. "The base service may handle it" is the
  author's answer, not yours to assume — and "no guard here" where the guard lives one line up, in a
  concern, or in the callee is the commonest decline there is.
- **A name you cannot find is not an absence.** A method or constant absent from the shown hunks can be a
  private method lower in the same file, or defined on the base class; the diff never shows that. Never
  write "is never defined" from a hunk.
- **The ticket is a contract only when it is quoted.** If the description does not carry the acceptance
  criterion, do not claim the code contradicts one; ask in one line, or leave it out.
- **A fix is a claim too.** "Add it to the dependency array", "gate the hook call", "move the check
  earlier" are claims about code you cannot see and rules already settled (a hook cannot be called
  conditionally; an unstable dependency re-runs the effect). Propose nothing whose safety you cannot read
  off the diff.
- **Name the caller or drop the state.** A finding about a state the code can reach ("slots are zero with
  no banner", "a flag lookup that hangs") points at the shown line that produces that state. If no shown
  caller can produce it, the state is hypothetical and the finding is declined.
- **A pattern the diff repeats is intent.** When the change repeats a shape (the same catalog block eight
  times, a route beside its sibling, the same guard twice) that repetition is a decision, not an
  oversight. Calling the pattern wrong needs the one thing you cannot see: the other occurrences' code.
- **Test findings quote the assertion.** "The title says X but the assertion checks Y" is a nit, not a
  finding; "the test is weak" without the missing assertion named is declined; and a test whose setup
  already covers it (`waitFor` retries, `getByRole('status')` present) is not missing it.
- **No hedges.** If the finding's sentence carries "if", "unless", "may", "could", "confirm" or "verify
  whether", the claim is not verified. Verify it from the diff and state it flatly, or drop it.

## The change's own contract decides first

A change is written to a ticket and a plan, and both are evidence of intent: an acceptance criterion that
names the label, the message, the gate, the default, or the scope settles the question before any judgement
about better code. Read the PR body for the ticket key, then the acceptance criteria and the plan appendix
entries it names, and quote the line you are contradicting. A finding that asks for copy an AC fixes
verbatim, a combined dialog the ACs keep separate, or a guard the plan places in another layer is a
decline, and it spends a reviewer turn being refuted.

When the contract and the code genuinely disagree, that is a question for the author — "AC 4.3 says the
frozen baseline applies on Save as new; the code passes `false` there" — not a graded defect. It is also
the one shape an implementer can act on.

## Anchors and counts

- Reproduce each cited `path:line` at the reviewed head.
- A finding about a payload field, parameter name, error shape or permission quotes the artefact that settles it — the serializer, the route, the service or the plan entry — and a claim whose source is unread is raised as a question, marked as one.
- Recount every number the report states (keys in a shape, files, lines) with a bounded command over the head copy. A claim that says 23 keys for a 22-key hash will also misjudge a parity claim resting on the same count.
- Check a cited line number against the file's length first. A citation past EOF means the diff was read, not the file, and the finding needs re-anchoring.

## Absence claims

Treat an absence claim as unproven until the whole file is read. A truncated diff window or a `head -n` excerpt is not the file, so "no test covers this path" and "no caller reads this param" are false when the rest was never read.

Re-run the search once in a second form before accepting a single empty result. A pattern that differs in case, sits under a path the pathspec excludes, or resolves through another module returns nothing while the definition exists:

```
git ls-tree -r --name-only <sha> | grep -i <name>
```

Confirm with the tree listing before writing "no such method".

## The mechanism you call missing

"A guard, marker, callback, dedupe or label is missing" is a claim about the code you did not read. Before
it becomes a finding, read the layer that would carry the mechanism, and name the line:

- the class hierarchy and every included concern, for a marker or skip path: `PayloadEncryptor#encrypt`
  returns early on a value carrying `_encrypted`, so a second pass cannot double-encrypt;
- the base class or sibling service, for `update_all`, callbacks and transaction rules a subclass inherits:
  the base service's `hide_member_link` also uses `update_all`, and an append-only fact table keeps what was
  true at write time;
- the module that owns the string or prefix a frontend line appears to drop — locale file, serializer,
  resolver — before reporting that a label is unpinned or duplicated;
- the create path's registration into the in-memory index, for a duplicate-entry claim: a new row is added
  to `transitions_by_key` when it is created, so a duplicate JSON entry reuses it;
- the hook's own dependency array and guards, for a stale-closure claim: `enabled` is already listed, and
  the hook skips its observers when the flag is false;
- the design-system component's forwarded props, for a handler an element "should" accept.

A finding that survives this says which line it read and why that line does not cover the case. One that
does not is the most common way a finding earns a decline.

## Claims resting on a file outside the change

A finding whose truth depends on a file the change does not touch names that file and the line read, inside the finding. The allowance to read a caller, sibling, or helper does not license an assertion about it: "the lookup is not in the diff, so if it does not trim, page one returns three items" is a pre-check, not a finding. Read the helper, then state what it does.

A removed guard is the same claim in the other direction. Deleting a check is a finding only when no upstream owner already enforces it, so the finding quotes that enforcement point, or states that none exists alongside the search that showed it.

## Diff markers

Decide that a line was **added** by this diff from the hunk, never from how the line reads. Content that is itself diff-shaped is indistinguishable from an addition in a plain diff read: an API Blueprint response is written `+ Response 403 (application/json)`, so a context line there and an added line look identical, and only a base comparison settles it:

```
gh api 'repos/OWNER/REPO/contents/PATH?ref=BASE_SHA' -H 'Accept: application/vnd.github.raw'
```

A "this pull request also changed an unrelated endpoint's docs" finding built on a misread marker is withdrawn material, and a withdrawn finding costs more trust than a missing one.

## Behaviour-change claims

Verify a "no behaviour change" or "unchanged when the flag is off" claim against the base revision, not the diff:

```
git show <merge-base>:<path>
```

Compare observable behaviour term by term: what renders, which request fires, with which params, on which path. A diff shows what was added and can never test a claim about what the base did. A new wrapper element that changes no behaviour is a documentation-accuracy note or a question, not a finding.

The comparison runs in both directions. A finding that says "now", "no longer", or "regressed" quotes the base-revision line it differs from. Where the line is identical at base and head, the condition predates the change: report it as pre-existing or drop it, and never as a consequence of this diff. "Unchanged by this change" is a result, not a defect. The exception is a line whose text is identical but whose reachability changed — a new caller, a widened mount or gate, a removed guard upstream, or a new input that now arrives at it. That defect is newly reachable and it is a consequence of this diff: cite the changed edge as the finding's subject and the unchanged line as downstream evidence.

An optional parameter added server-side is inert until every caller sends it, so a server-only fix does not fix the user-visible path. `field_metadata` gained an optional `payroll_info_id`, and the web client's `useFetchFieldMetadata` still builds the URL with no query parameters and accepts only `onComplete` and `onFailed`, so the page keeps receiving the unfiltered fields. Read the client call site and either state the user-visible consequence that caller actually produces, or require the follow-up that names the caller; a merged server change alone is not evidence that the behaviour changed.

## Equivalence and cycle claims

An equivalence or cycle claim is settled by the mechanism, not by the resemblance.

- For an equivalence claim, compare the two outputs on identical inputs. A fallback that emits a bare name is not the builder branch that emits a name plus a count, and a requirement pinning the flag-off shape turns on exactly that difference, so accepting a "duplicated implementation" finding deletes a deliberate divergence.
- For a circular-import claim, read the other module's module-scope reads. A re-export list and a closure body are not evaluation-time reads, so a real cycle can still never throw. Refute the crash, and keep the layering inversion as its own finding instead of dropping both.

## Semantics at the pinned version

A claim about what a language, framework or library does is settled by that version's source, not by
resemblance. Read the version the repository pins — `package.json`, `Gemfile.lock`, the design-system
package — then quote the mechanism you are relying on:

- Ruby: block forwarding (`Enumerable#to_set` passes its block to `Set.new`, so the set holds the names),
  `ActiveSupport::TimeZone[nil]` raising `ArgumentError`, `find_each` returning a lazy `Enumerator` so
  `.select` buys nothing, `next` ending a block that is the method's last expression, `GC.stat` being
  process-wide rather than per request.
- React: two setters called in one effect body batch into a single render on React 18 and later, so a "torn
  render" needs a mechanism that separates them — an `await`, a timeout, a second effect, or a stale
  closure — and the finding names which. A hook cannot be called conditionally, so a flag gates its body
  (`useColumnFreeze({ enabled })`), not its call. Identity questions about primitives (`string`,
  `undefined`) are value comparisons, not reference churn.
- Design-system and form libraries: which props a component forwards (`Hero Design Box` forwards `onClick`
  plus `aria-*`/`data-*`, and drops `onMouseDown`/`onBlur`), which role a picker row renders as (`menuitem`,
  not `option`), and which prop a field wrapper calls before dispatch (a `redux-form` `ConnectedField`
  calls `onChange` before dispatching, so a custom `onReferenceChange` does run).

When the version cannot be read in this run, the claim is an observation graded Low at most, and it names
the source that would settle it.

## Guards and mirrors

A missing cohort or permission guard is a finding only after its mirror surface is read. When a change adds a gate beside similar gates, a neighbour's exclusion comment describes that neighbour's feature, not a convention for every gate in the file. Read the surface whose data the new feature reads (the endpoint, service, card, or screen it mirrors) and match its cohort. Naming the mirror surface is what makes the finding checkable; without it the implementer adds a guard the product does not want, and the requirement that follows contradicts the surface the feature exists to match.

## A claim that names a second site

A claim about two implementations, two call sites, or a reachable path quotes the other site and the arguments it receives. "The same read fires twice", "the guard cannot be true", and "the other endpoint allows more" each name both locations and what differs between them — the member, organisation, or scope each passes, or the lock and transaction each runs under. A re-read inside `with_lock` or a transactional reload is the ordinary way a guard becomes reachable after a reviewer has checked it, so a reachability claim names the boundary it survives. A call count with one site quoted is a question about the second site, not a graded finding.

## The cohort of the evidence

An observation carries the population it was taken from: a product, a platform, a plan, a tenant, a locale. State that cohort in the same sentence as the evidence, and drop the finding when the change ships to a different one. A behaviour seen on one product's data is not a defect in a change gated to another, and carrying it across produces a finding the author cannot act on: the code they are asked to fix governs a population the observation never covered.

## A comment that asks is not a finding

A finding carries three things: the mechanism, the consequence, and the change it wants. When one is
missing, what is left is a question, and a question is one line or nothing — "is this intended?" costs the
author a turn and teaches nobody. Three shapes recur:

- restating a trade-off the code or the plan already documents ("this recomputes, but memoising across
  requests would hold a stale date");
- asking for a change whose real cost is another repository, another task, or a product decision — say so
  in one sentence and name whose call it is;
- spending the slot on wording, naming or structure the acceptance criteria fixed verbatim.

State the risk once, grade it Low or leave it out.

## Bodies and threads

Treat the pull request body as a claim pinned to the head revision, not as context to hand forward. A body can document a mechanism the head removed (a hook deleted by a later refactor, a renamed API), describe a signature that no longer exists, or carry a stale changed-file count. Verify its mechanism claims against head before they reach a finding, and report a stale body as a hygiene item rather than a code finding.

Check a prior thread the same way. A finding that quotes code absent from head is stale by mechanism even when the line it anchors to still resolves.

A body that lists a file the head does not contain is a missing-change finding when that file is what enforces the rule, not only a hygiene note. A description naming two migrations for a check constraint while the diff and `db/schema.rb` carry neither leaves the relaxed rule enforced by the model validation alone, which is a different contract from the one described. Reconcile the body's file list against `--json files`, then decide which of the two it is.
