# Definition Checklist

Walk the dimensions in this order. Earlier dimensions typically explain a larger share
of a gap than later ones.

| # | Dimension | Question to settle | Typical gap size |
|---|---|---|---|
| 1 | Population | Same entity set? (all customers vs new, all rows vs deduplicated, excluded internal/test accounts) | large |
| 2 | Period boundary | Same start/end and timezone? (UTC day vs local day, calendar month vs billing period) | large |
| 3 | Status filter | Draft, void, canceled, failed, test-mode records included in one system only? | medium |
| 4 | Refunds and voids | Attributed to the refund date or the original charge date? Included at all? | medium |
| 5 | Gross vs net | Fees, shipping, tax, discounts, commission included or excluded? | medium to large |
| 6 | Currency | Original currency vs converted; which rate and which date? | medium |
| 7 | Deduplication | Event counted per session, per user, or per order? Retries counted twice? | small to medium |
| 8 | Attribution | Click date, conversion date, or windowed attribution (7-day click, 1-day view)? | medium |
| 9 | Timing / latency | One system still ingesting; pull timestamps differ? | small to large |
| 10 | Rounding | Whole units vs cents, banker's rounding, summed-then-rounded vs rounded-then-summed | small |

## Reconciliation JSON shape

`scripts/delta_check.py` consumes a single JSON file:

```json
{
  "metric": "revenue_monthly",
  "canonical": {"value": 48210.55, "owner": "accounting", "period": "2026-11-01/2026-11-30 America/Phoenix"},
  "alternate": {"value": 50118.20, "source": "billing_dashboard", "period": "2026-11-01/2026-11-30 UTC"},
  "rows": [
    {"cause": "period_boundary", "amount": 1897.65, "evidence": "billing period ends 2026-12-01T00:00Z", "open": false},
    {"cause": "timezone_day_shift", "amount": 10.00, "evidence": "last local day counted in Dec by billing", "open": false}
  ]
}
```

Each field name must occur only once within a JSON object. The checker rejects duplicate
fields rather than guessing which value to use.

Fields per row: `cause` (short slug), `amount` (signed number in the metric's unit),
`evidence` (one line naming the source and filter), `open` (optional boolean, default false).
The tool checks `sum(rows.amount) == alternate.value - canonical.value` within
`tolerance` (default: 0.01). Set `"tolerance"` at the top level for a report-specific
threshold. An explicit `--tolerance NUMBER` overrides that threshold for one run,
including `--tolerance 0` for an exact match. Both values must be finite and
non-negative. Arithmetic uses exact decimal sums and differences, independent of
row order. Each numeric input (including amounts on open rows and both tolerance
values) supports at most 4096 coefficient digits, with both its decimal exponent
and adjusted exponent (the highest occupied decimal place) between -4096 and 4096.
Unsupported inputs exit 2 without a balance result. Rows marked
`"open": true` are excluded from the sum and must be listed in the report's open items.

## Done-when

- `python3 scripts/delta_check.py reconciliation.json` exits 0.
- The report names the owner system and the filter for every number quoted.
- Any row excluded from the sum appears under Open items.
