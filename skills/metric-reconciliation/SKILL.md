---
name: metric-reconciliation
description: "Use when two systems disagree on the same business number (revenue, orders, sessions, customers, leads), or when the user asks which figure to trust. Traces the metric to its owner system, isolates the definition difference that explains the gap, and reports one canonical answer with its cited source."
---

# Metric Reconciliation

When a billing tool, an accounting ledger, a store admin and a spreadsheet show four
different numbers for "revenue last month", the gap is almost never arithmetic. It is
a definition difference: period boundary, refund handling, gross vs net, currency
basis, population, or attribution. This skill isolates that difference, names the
system that owns the metric, and ends with one answer the user can repeat.

## When to use

- The user compares two dashboards and asks "why does X say A and Y say B?"
- A reported number is challenged or cannot be reproduced
- A metric definition has to be written down before a report ships
- Near boundary: a plain "what was revenue last month?" with a single connected
  source needs only a source-cited pull, not a full reconciliation.

## Core rules

1. **Every metric has one owner system.** Revenue belongs to billing or accounting;
   sessions to analytics; clicks to the search console; pipeline to the CRM. A
   dashboard is an aggregator, never the owner.
2. **Pull, do not estimate.** If the tool needed for a number is not connected, stop
   and report the missing connector. Never interpolate, never reuse a cached number
   without its pull timestamp.
3. **Match the period exactly.** State start, end, and timezone with every value. A
   month is not always a calendar month, and a day ends at different UTC offsets in
   different tools.
4. **One cause per row.** A reconciliation table has one row per suspected cause
   with an amount and its evidence, not a paragraph of theories.
5. **One canonical number.** Close with a single value, its owner system, the filter
   used, the as-of timestamp, and what the other number is the output of.

## Workflow

### 1. Define the question precisely
Write the metric, the entity level (transaction, order, customer, subscription), the
period with timezone, and the unit or currency. When any of these is ambiguous, ask
once and record the answer.

### 2. Identify the owner system
Use [`references/owner-system-map.md`](references/owner-system-map.md) to find which
system of record owns the metric. When two systems could own it, decide by the event
source: the system that created the record owns it; the other one holds a copy.

### 3. Pull both numbers with their definition
For each number record: source tool, query or filter, period, pull timestamp, and the
system's own definition. A number without a filter is not evidence.

### 4. Walk the definition checklist
Check each dimension in [`references/definition-checklist.md`](references/definition-checklist.md),
largest-share candidates first: population, period boundary, refunds and voids,
gross vs net, currency conversion, deduplication, attribution window, status filter
(draft vs published, test vs live).

### 5. Build and check the reconciliation table
One row per cause with its amount. Check the rows sum to the measured gap:

```bash
python3 scripts/delta_check.py reconciliation.json
```

The JSON shape and tolerance rules are in [`references/definition-checklist.md`](references/definition-checklist.md).
If the sum does not match within tolerance, the largest unexplained row stays open.
Report it open instead of forcing it closed.

### 6. Report
Use the output contract:

```
Answer:     <canonical number> | Owner: <system> | Period: <start..end TZ> | As of: <timestamp>
Alternate:  <value> from <system> = <one-line cause>
Gap table:  Cause | Amount | Evidence
Open items: <unexplained rows, or none>
```

## Gotchas

- A timezone boundary is the most common single-day gap: UTC "yesterday" is not local yesterday.
- Refunds land on the refund date in accounting and on the original charge date in some billing reports.
- Gross vs net of fees, shipping, or tax explains large gaps that look like missing money.
- Each system may convert currency with its own rate on its own date; compare in the original currency first.
- Dashboards cache for hours; always record the pull timestamp next to the value.
- An event counted once per session in analytics and once per user in billing is a definition difference, not a bug.
- Test-mode or draft records leak into totals more often than any math error.
- Two "active customer" counts differ by the definition of churn: cancel date vs period end.

## Operating Contract

- Direct actions: reading connected sources, computing differences, writing the reconciliation report.
- Escalate before: editing source records, re-running a close, sending a correction to a customer, or when a gap stays unexplained after the checklist.
- Evidence-backed pushback: challenge any claim that one system is "wrong" without a named definition difference and its amount.
- Feedback loop: add each newly seen cause to [`references/definition-checklist.md`](references/definition-checklist.md).

## Definition of done

`scripts/delta_check.py` exits 0 on the reconciliation JSON, and every row of the
report names a source and a filter.
