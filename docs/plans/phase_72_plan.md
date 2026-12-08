# Phase 72 — Audit every decline, in as many calls as it takes

The decline audit was capped at 20 findings per review. On a real PR that meant 20 of 29 declines were
judged and the rest silently skipped — the card looked like a complete answer when it was a truncated
one. "All of them" is the useful behaviour, and the cap was buying nothing: the prompt cost is linear in
findings, so the fix is more calls, not fewer findings.

## Objective & Scope

**In scope**

- `AUDIT_BATCH = 20` is the **per-call** size, not the number of findings audited. A review with 29
  declines makes two calls (20 + 9) and returns 29 rows.
- `MAX_AUDITED` becomes a guard, raised to 200, and logs when it bites — a pathological PR cannot spend
  without limit, but nothing normal is truncated.
- A batch that fails is skipped and the batches that succeeded are still stored, so one bad call costs
  that batch, not the audit. If every batch fails, nothing is written (as before).
- One log line reports findings and calls.

**Out of scope**

- No progress events per batch (the audit runs inside ingest, which already reports 94/95%).
- No change to what a decline *is* (phase 71) or to the card.
- No retry of a failed batch: a re-run redoes it, and a silent retry loop would double the spend.

## High-Level Design

```mermaid
sequenceDiagram
    participant A as audit()
    participant E as entries (all declines)
    participant L as llm_service
    A->>E: collect (no cap below MAX_AUDITED)
    A->>A: _batches(entries, 20)
    loop each batch
        A->>L: generate(batch prompt, json)
        L-->>A: assessments
        A->>A: rows += merge(batch)
    end
    A-->>A: json.dumps(rows) or None if nothing usable
```

## API Contracts & Schema

None — no migration, no endpoint change. `decline_audit` already stores a JSON list; it just has more
rows in it now.

## Target File Map

**New** — `docs/plans/phase_72_plan.md`.

**Changed** — `backend/app/services/decline_audit_service.py` (`AUDIT_BATCH`, `MAX_AUDITED`, `_batches`,
the loop in `audit`), `backend/tests/test_decline_audit.py` (25 findings → 2 calls, 25 rows),
`README.md`, `CHANGELOG.md`.

## Ordered Steps

1. Plan — this file.
2. Constants + `_batches`.
3. `audit()` — loop, per-batch failure isolation, merged rows.
4. Tests — no cap, two calls, every row kept.
5. Re-run the audit against review 161 to confirm 29 rows, then docs and the gate.

## Verification

- `pytest -q` green: `test_entries_are_not_capped_at_one_prompt` (25 entries) and
  `test_the_audit_uses_one_call_per_batch_and_keeps_every_row` (2 calls, 25 rows).
- Live: the audit for review 161 returns every declined finding (29) instead of 20, stored on the review.
