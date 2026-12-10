# Leave domain review

Review rules for leave features: balances and corrections, accrual and tenure, requests and approvals, categories and policies, payroll synchronisation, reporting, and the scenario matrix a change has to cover. Each bullet is one rule; where a rule conflicts with the code under review, the code wins.

This file is the entry point and the rule for choosing its subject files. Read the one section the change is about — a
balance read is not a category change — and open a second only when the change crosses that seam. Each file is small
enough to read whole; the set is 78 KB, so a review that loads all of it pays for six subjects it never uses.

## Choose from the change, not the title

| Read | When the change touches |
|------|-------------------------|
| `references/leave-domain/balances-and-corrections.md` | a balance read, a balance correction or adjustment, eligibility, a leave-unit conversion, a balance projection, a terminated member's balance, carry-over, or the negative-balance guard |
| `references/leave-domain/accrual-and-tenure.md` | accrual, a leave year or its reset, tenure or service duration, a policy anniversary, a tier, carry-over expiry, or an accrual job |
| `references/leave-domain/requests-and-approvals.md` | a leave request or its payload, validation, approval or rejection, a cancellation, a partial day or unit boundary, a bulk import, or a request's state |
| `references/leave-domain/categories-and-policies.md` | a leave category, a leave policy, leave settings, entitlement, assignment, blackout periods, or the setup wizard |
| `references/leave-domain/payroll-synchronisation.md` | a payroll sync, a balance or category pushed to payroll, a provider mapping, a pay run, or a sync job and its retry |
| `references/leave-domain/reporting-and-exports.md` | a leave report, an export, a report digest or a mailer that reports leave |
| `references/leave-domain/scenario-coverage.md` | the matrix a change has to cover, and any change crossing Leave–Workflow or Leave–Payroll |

## Rules for the choice

- One section is the default: a balance read is not a category change. Read a second only when the change crosses the seam between two, and name both in the ledger.
- A change that crosses Leave–Workflow or Leave–Payroll also reads `references/leave-domain/scenario-coverage.md`, which names the matrix cells that have to be tested.
- Where the surface is genuinely unclear, read `references/leave-domain/balances-and-corrections.md` and `references/leave-domain/scenario-coverage.md` together and record the uncertainty in the ledger.
