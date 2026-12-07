# Phase 73 — The audit must read the threads this review just imported

The decline audit still returned "nothing declined" on a real re-run (review 163) even though the same
review's imported threads held eight author replies. The data was there; the audit could not see it.

## Root cause

`execute()` adds imported threads with `db.add(thread)` — it never appends them to `review.threads`, and
by the time the audit runs, that relationship has already been loaded (empty). `evidence_from_imports(review)`
iterates `review.threads`, so it read a stale collection: zero imported replies, zero evidence, no entries,
`decline_audit = NULL`. The same query from a fresh session (the API, or our own diagnosis) sees all of
them — which is why the count differed between "at ingest" and "after".

This is the class of bug the original phase-71 tests could not catch: they built objects directly and
never exercised the session's identity map.

## Objective & Scope

**In scope**

- `audit()` flushes the session and expires `review.threads` before collecting evidence, so the import it
  just performed is visible. A flush inside the ingest transaction is safe — the same transaction commits
  the threads a few lines later.
- A unit test that simulates the stale relationship: the review starts with an empty collection, `expire`
  repopulates it, and the audit must still find the decline.

**Out of scope**

- No change to how threads are attached during ingest (`db.add` is fine; the audit was the one assuming a
  relationship it had not refreshed).
- No change to the decline definition or to batching.

## High-Level Design

```mermaid
sequenceDiagram
    participant P as execute()
    participant R as review.threads (loaded, empty)
    participant A as audit()
    participant DB as session
    P->>DB: db.add(imported threads)
    P->>A: audit(db, review, files)
    A->>DB: flush()
    A->>DB: expire(review, ["threads"])
    DB-->>A: threads (import included)
    A-->>P: rows
```

## API Contracts & Schema

None — no migration, no endpoint change.

## Target File Map

**New** — `docs/plans/phase_73_plan.md`.

**Changed** — `backend/app/services/decline_audit_service.py`, `backend/tests/test_decline_audit.py`,
`CHANGELOG.md`.

## Ordered Steps

1. Plan — this file.
2. `audit()` — flush + expire through a guarded helper (a stub session in tests has neither).
3. Test — stale collection, evidence found anyway.
4. Live check — re-run the audit for review 163 and confirm the eight declines are judged.

## Verification

- `pytest -q` green, including the new staleness test.
- Review 163: the audit stores rows for the eight declined findings instead of `NULL`.
