# Judging whether a change can merge without affecting production

Use when the operator asks whether a change is isolated, whether it can merge, or whether it can ship
without touching production. This is a reachability question, not a code-quality question: a change is
isolated when nothing in production can execute it, and "the files are all in one folder" is not that.

Answer in three parts — reachability, shared-code blast radius, backend coupling — then a numbered list
of conditions that would make the merge safe. "Isolated in code: yes" and "a no-op for production: no"
are both true answers and usually are at the same time.

## 1. Pin production, then the head

Production is the base branch as the server holds it, not your checkout and not the pull request head:

```
gh api repos/OWNER/REPO/git/ref/heads/<base> --jq .object.sha
```

A local base branch is routinely behind, so every "does master consume this" search runs against the
fetched server ref. Read the head the same way. Record both in the report.

**Print the branch the checkout is on before any local read.** A shared worktree is often parked on a
sandbox or feature branch, so a bare `cat`, `rg` or `git grep` answers about that branch while the output
reads like production. Every production claim names its ref — `git show origin/<base>:<path>` — or is
discarded and re-read from the ref. The way this surfaces is a sentence of the form "the base branch has
no such consumer", which then has to be retracted once the file turns out to exist on the other branch.

## 2. Inventory the boundary

List the changed files and the directories they fall in, then assert the claim out loud: which files sit
outside the feature module, and what each one is (a mount site, a spec, a barrel). A change whose every
path is inside one module plus two mount lines has a small blast radius; say it with the paths.

Also check the packaging boundary: a path under `packages/`, a shared util, a theme, a locale file or a
barrel exported across modules is shared surface however few lines it changes.

## 3. Reachability: latent, or the same audience

Find the mount site and read its conditional, then read the gate selector's composition. Two outcomes,
and they mean opposite things:

- **Latent** — the new code is behind a flag, permission or config key that nothing emits yet. It cannot
  run in production until something else ships, and that dependency is the finding.
- **Same-audience swap** — the new component replaces one already rendered inside an existing
  conditional. There is no new flag and no new cohort: the users who see a card today see a different
  card on the next release, independent of any backend branch.

**A module mounted from several sites gets one gate reading per site.** An importer found in Step 4 is a
path, not an audience: the same component can sit behind a released flag on one surface and behind the
unreleased one on another. Trace each mount's own conditional up to a user-visible surface before calling
that surface live. A secondary consumer that reaches the module through the same gate as the primary one
is dark too, and reporting it as live overstates the blast radius while burying the one sentence the
operator needs. When the operator supplies a release fact the repository cannot show — this flag is not
released, this branch is not deployed — take it as the gate reading for every mount behind that flag,
re-derive the verdict from it, and correct the earlier conclusion in place rather than appending the new
one below it.

The mistake is inferring dormancy from "it is behind a flag" without reading the selector. The flag may
already be on for a live cohort, and the replaced component may be the one that cohort is looking at
right now. State which case it is, and if the answer depends on flag state you cannot read from the
repository, say so and name the check the operator has to run.

**A permission key does not name its flag.** Expanding the mount conditional to permission keys is half
the reading; the other half is the predicate that emits each key. Read it, then state what turns the key
on: two keys can hang off the same OR of flags, so a key whose name matches the legacy flag is still lit
by the new one, and "the new flag is off" does not close a gate that the other flag opens. Quote the
predicate and its emission sites (`app/policies/*.rb` and the permissions service that emits the key),
and phrase the release condition as every flag behind the key being off, rather than naming one flag.

## 4. Shared-code blast radius

For every modified file outside the new tree, grep the **base branch**, not the head, for its importers:

```
git grep -n "apiCalls/<module>" origin/<base> -- 'apps/*' | grep -v __tests__
```

For each importer decide first whether it is live — trace its own mount gate to a user-visible surface —
and only then whether the change is behaviour-preserving, and prove that from the producing
helper rather than assuming. A change from one path builder to another is often already equivalent: if
both the old and new selectors emit `${orgScope}/members/${someone}`, the URL does not move, and the
proof is those two selector definitions side by side in the report.

Then look for the callers nobody updated:

```
gh api repos/OWNER/REPO/contents/<path>?ref=<base> --jq .sha
gh api repos/OWNER/REPO/contents/<path>?ref=<head> --jq .sha
```

A file absent from the diff with an identical blob still calls the old shape. A removed parameter leaves
that call with an extra argument: harmless where types are stripped, a compile error where they are not,
and a silent behaviour change when the ignored argument was the one that selected the right subject.

## 5. Backend coupling

For every field the change newly reads from the API, search the base branch for it:

```
git grep -l '<field>' origin/<base> -- app
```

Build a table of absent field, the exact fallback expression that renders instead, and what the user
sees. Separate two kinds:

- **clean** — guarded by a null check, so the line is omitted and nothing looks wrong;
- **substituted** — `field ?? other_field` renders a different quantity than the label promises, which is
a wrong number rather than a blank.

A contract that distinguishes `null = unavailable` from `0 = ineligible` is the one that degrades worst
under `??`, because every unavailable value becomes a plausible figure. Name the label the fallback lands
under; that is what the reader needs.

## 6. The build gate

```
gh pr checks <n>
```

List what actually ran on the head. When the suite is guardrails, secret scanning and housekeeping with
no build, test or type-check job, say plainly that nothing verifies the code compiles and that merging on
those checks is unverified — and that the leftover-caller and fallback items above would not be caught.
A green check suite is not compile proof.

## 7. Bundle and parity

- **Bundle:** a lazy entry (`Loadable(() => import(...))`, a dynamic import, a route-level chunk) keeps
  the new tree out of the main bundle for anyone who never renders it. That is a real isolation fact and
  worth one line.
- **Parity:** list what the replaced component did that the new one must reproduce — auto-sync on mount,
  refresh cooldown, empty state, segmented bar, test ids — and check each against the new code. Report a
  missing one as a parity question with the capability named, not as a defect, unless the acceptance
  criteria require it.

## 8. Close with conditions

End with the numbered list that would make the merge safe: confirm the flag state or ship the backend
first; fix the leftover caller; get a build and a test run on the head; re-review the commits since the
last blocking review. Each condition names what it unblocks, so the operator can accept the risk one
line at a time instead of reading a verdict as a refusal.
