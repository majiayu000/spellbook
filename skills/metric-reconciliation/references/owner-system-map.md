# Owner System Map

The system that created the record owns the metric. Dashboards and reports are
aggregators; when they disagree with the owner, the owner wins and the aggregator's
filter is the bug.

| Metric | Owner system | Common aggregator copies | Frequent cause of disagreement |
|---|---|---|---|
| Revenue (booked) | CRM or order system | BI dashboard, spreadsheet | pipeline stage filter, excluded discounts |
| Revenue (recognized) | Accounting ledger | Billing dashboard, BI | cash vs accrual basis, deferred revenue |
| Payments collected | Billing / payment processor | Accounting (bank feed) | payout timing, fees netted, refunds |
| Orders | Store or commerce platform | Analytics, BI | test orders, draft carts, cancellations |
| Units sold | Commerce platform | Warehouse / 3PL system | bundles expanded or counted as one SKU |
| Subscriptions / MRR | Billing system | CRM, BI | trial vs active, upgrades mid-period, churn date |
| Active customers | CRM or product database | Analytics, BI | churn definition, internal accounts |
| Sessions / users | Web analytics | Ad platforms, BI | timezone, bot filtering, cookie consent |
| Clicks / impressions | Search console or ad platform | Analytics, BI | attribution model, sampling, latency |
| Leads | CRM | Form tool, ad platform | deduplication, spam filtering, form test entries |
| Pipeline / opportunity value | CRM | Forecast sheet | close date movement, probability weighting |

## Tie-break rule

When two systems both plausibly own a number, compare the creation event:

- The system where the record was first created owns the truth for count and amount.
- The other system holds a copy; its number is evidence of its sync, not of the event.

If neither system created the record (both import from a third one), the third system is
the owner even when it is not connected. Report the chain instead of picking a side.
