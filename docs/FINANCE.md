# Module 7 – Financial management and expense tracking

All money is stored as `DECIMAL(14,2)` in Indian Rupees (₹), added up with Python `Decimal` (never floats) and sent
by the API as strings such as `"18500.00"`. The web app shows it as `₹18,500.00` (Indian digit grouping).

Code: `backend/app/models/finance.py`, `services/finance_service.py`, `schemas/finance.py`,
`blueprints/finance.py`; React `frontend/src/pages/finance/`. Tests: `backend/tests/test_finance.py`,
`frontend/src/test/finance.test.jsx`. Migration `5cc0f1cd176b`.

## Tables
| Table | What it holds | Never deleted because… |
|---|---|---|
| `budget_lines` | project budget split by category (+ optional stage); unique per (project, category, stage) | a removed line is set to ₹0; every change audited with old and new amount |
| `vendors` | name, phone, GSTIN, address, `is_active` – shared by all projects | deactivated instead |
| `finance_transactions` | date, project, area/stage (optional), category, description, vendor, amount, payment mode, reference no., receipt file, entered_by, status, approved_by, review note | no delete endpoint; a mistake is rejected (with a reason) |
| `labour_payments` | 1:1 with a labour transaction: worker (account **or** typed name), days, rate, amount | same as its transaction |

Categories: Material, Labour, Equipment, Subcontractor, Overheads, Other.
Payment modes: Cash, Bank transfer, UPI, Cheque, Card, Other.

## Who can do what
"PM" means the **effective** project role (lower of system role and project role), as everywhere else.

| | Admin | PM of the project | Site Engineer | Worker | Non-member |
|---|---|---|---|---|---|
| See budget summary, all transactions | ✅ all projects | ✅ | ❌ (403) | ❌ | 404 |
| Enter expenses / labour payments | ✅ | ✅ | ✅ | ❌ | 404 |
| See transactions they entered | ✅ | ✅ | ✅ only their own | ❌ | 404 |
| Edit a **pending** transaction | ✅ | ✅ | only their own | ❌ | – |
| Approve | ✅ (also their own) | ✅ **not their own** | ❌ | ❌ | – |
| Reject (reason required) | ✅ | ✅ (own = withdraw) | ❌ | ❌ | – |
| Set budget split | ✅ | ✅ | ❌ | ❌ | 404 |
| Vendors | add / edit / deactivate | add / edit / deactivate | names only (picker) | ❌ | – |
| My payments | – | – | – | ✅ own labour payments only | – |

## Approval flow
1. An Engineer or PM enters an expense → status **pending**. The project's PMs (not the person who entered it) get an
   `expense_submitted` notification; if that person is the only PM, the Admin is told instead.
2. While pending, the person who entered it (or a PM/Admin) may edit it or attach/replace the receipt. Edits are
   audited (`finance.edited` with the changed field names).
3. An Admin/PM **approves** (optional note) or **rejects** (note required, 3–500 characters). Rejection notifies the
   person who entered it (`expense_rejected`). Nobody approves their own entry except the Admin
   (`403 SELF_APPROVAL_NOT_ALLOWED`).
4. Approved and rejected transactions are **locked** (`409 TRANSACTION_LOCKED`). A correction of an approved expense
   (a reversal entry) is future work.

Audit actions: `finance.created`, `finance.edited`, `finance.receipt_added`, `finance.receipt_replaced`,
`finance.approved`, `finance.rejected`, `budget.changed`, `vendor.created`, `vendor.updated`.

## Labour payments
Category **Labour** needs a worker (a Worker member of the project – who then sees it under *My payments* – or a typed
name for a labourer without an account), days (0.5 steps allowed) and a daily rate. The server computes
**amount = days × rate**; a different amount sent by the client is refused (422). Other categories may not carry
labour fields. A labour transaction cannot be changed to another category.

## Receipts
Optional. JPG, PNG, WEBP or PDF, up to `MAX_RECEIPT_MB` (10 MB). Checked by content, not by name: images are fully
decoded by Pillow and the real format must match the extension; a PDF must start with `%PDF-` and end with `%%EOF`.
Stored through `StorageService` under `finance/<project>/<date>/<uuid>.<ext>` with its SHA-256, served only to people
who can see the transaction (`private, no-cache`). Replacing a receipt keeps the old file in storage.

## Budget vs actual
- **Spent** = approved transactions only. **Pending** is shown separately. Rejected never counts.
- Tables per category and per stage (plus "Not linked to a stage"): budget, spent, pending, remaining, % used, status.
- Status: `ok` below 90 %, `near` from 90 % (`FINANCE_NEAR_LIMIT_PERCENT`), `over` above 100 %,
  `no_budget` = money spent where no budget was set, `none` = nothing budgeted or spent.
- A whole-project row compares approved spend with the project budget.
- If the budget split adds up to more than the project budget this is a **warning**, not an error.
- Alerts are listed on the summary; when an approval or budget change makes a line `over` / `no_budget`, the PMs get
  one `over_budget` notification per line (dedupe key `over_budget:<project>:<scope>:<line>`).

## Spend vs progress check (the explainable rule)
```
Spent %    = approved spend ÷ project budget × 100
Verified % = existing verified progress (stages signed off by a PM/Admin) – never the AI estimate
FLAG when  Spent % − Verified % ≥ 20 points  AND  Spent % ≥ 10 %
```
Both numbers are configurable: `FINANCE_SPEND_GAP_POINTS` (20) and `FINANCE_MIN_SPEND_PERCENT` (10).
The summary returns the numbers, the rule text and an explanation, e.g. *"62% of the budget is spent but only 15% of
the work is verified (gap 47 points, limit 20). Check where the money went."*
It says **"Cannot check"** with the reason when the project budget is ₹0 or the project has no site areas (no
verified progress exists) – it never guesses a number.

Why this rule: it is simple to explain in a review meeting, uses only figures a person has signed off, and the
minimum-spend condition avoids alarms on day one (when 3 % spent vs 0 % verified is normal). Limitations: costs are
not linear with stage weights (e.g. foundations are expensive early), so a flag means "look at this", not "fraud".

## Screens
- **Finance** (Admin, PM): project picker and tabs *Budget summary*, *Transactions* (filters: status, category, stage,
  area, vendor, date range, search; totals per status), *Add expense* (with receipt and labour section),
  *Approvals*, *Set budget*, *Vendors*.
- **Finance** (Site Engineer): *My expenses* and *Add expense* only.
- **My payments** (Worker): big-button home → list of their own labour payments with approved/pending totals.

No demo finance data is created by `flask seed-demo`; figures appear only when someone enters them.
