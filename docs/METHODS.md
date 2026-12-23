# Methods and evidence

[Project overview](../README.md) · [Local setup](LOCAL.md)

## Two ways to explore the same business question

The Netlify portfolio loads saved aggregates and performs local browser calculations. The optional Python service was rebuilt against the earlier React client's [API contract](../frontend/openapi.json). Its models and benchmark history are independent of the recorded public runs.

```mermaid
flowchart TD
    A["Published state and month aggregates"] --> B["React showcase and saved examples"]
    B --> C["Static Netlify site"]
    D["Local Olist CSV files"] --> E["Order and item checks"]
    E --> F["SQLite reporting tables"]
    F --> G["FastAPI and Python models"]
    G --> H["Signed-in React dashboard"]
    H --> I["Optional Groq question"]
    I --> J["Restricted SQL reader"]
    F --> J
    J --> H
```

## What the numbers mean

| Measure | Definition |
| --- | --- |
| Orders | Count each order ID once in its purchase month. Keep all statuses, including cancelled and unavailable orders. |
| Gross bookings | Sum item price plus freight in integer centavos. An order without lines contributes zero bookings and still counts as an order. This measure is different from cash received, recognised revenue or profit. |
| Delivered bookings | Apply the delivered-status filter to the same money calculation. This explains why Ask can return a lower number than Detect. |
| Geography | Attribute each order to the customer's state, including the Federal District. Rank by bookings before calculating market share. |
| Late rate | Divide deliveries after the estimated timestamp by delivered orders with both timestamps. Timestamps are compared at their recorded precision, including time of day. |
| Buyers | Group by `customer_unique_id`. RFM uses buyers with delivered orders. A buyer can appear in more than one state, so summing state buyer counts can overcount people. |

### The promotion decision

| Purchase month | Orders | Gross bookings | Measured deliveries | Late | Late rate |
| --- | ---: | ---: | ---: | ---: | ---: |
| October 2017 | 4,631 | R$769,312.37 | 4,478 | 237 | 5.29% |
| November 2017 | 7,544 | R$1,179,143.77 | 7,288 | 1,043 | 14.31% |

November gross bookings increased by **R$409,831.40**. The comparison attributes the effect of volume to the change in orders multiplied by the earlier average order value. The remaining change captures the shift in average order value at the new volume. This is an accounting decomposition. It cannot establish which operational change caused the delays.

The saved Ask example counts only delivered orders. For November 2017 that yields **R$1,153,364.20**. The difference from gross bookings comes from the status filter.

### Reproducibility

The [importer](../backend/ingest.py) loads the relevant CSV columns, validates identifiers, enforces key constraints and builds an order-level facts table. Reviews and payments stay separate from line totals. Joining all three tables directly on order ID could multiply item values. Missing delivery dates stay unmeasured. Product categories fall back to the original name or an uncategorised group if no translation exists.

The [validator](../backend/validate.py) compares the import with [the state snapshot](../frontend/showcase/states.json) and [the monthly evidence](../frontend/showcase/evidence.json). In a run on the public Olist extract, all 27 state counts, distinct buyer counts and booking totals matched. Both highlighted months matched on orders, gross bookings, cancellations, measured deliveries and late deliveries. November delivered bookings matched separately.

The Case Study also labels a separate analysis covering repeat buyers, seller concentration and delivery extremes. Those additional findings are outside this reconciliation. The private client's legacy field `net_product_sales_brl` contains item subtotals in the rebuilt service. Its name should not be interpreted as audited net sales.

## Delivery risk

The outcome is whether a measured delivery arrived after its estimated timestamp. A Brier score averages the squared difference between each predicted probability and the observed outcome. Lower is better.

| Experiment | Model | Baseline | Interpretation |
| --- | ---: | ---: | --- |
| Saved public evidence | 0.053066 | 0.052538 | The baseline performed better. |
| Rebuilt logistic regression | 0.050600 | 0.050461 | The constant training-rate baseline also performed better on this split. |

Read each row independently. The [saved scores](../frontend/showcase/dataModel.ts) came from an earlier experiment. The rebuild uses its own feature set and holdout, so the two rows cannot measure improvement between versions.

The [rebuilt model](../backend/insights.py) uses customer state and the promised lead time available at purchase. It separates the last portion of purchase dates at the 80th percentile. Training includes only deliveries already observed before the boundary. Validation starts on **24 May 2018** in the tested extract. There were **19,579** eligible validation orders and **394** orders without a measurable validation outcome. Regional ranges are Wilson intervals for observed rates. They describe past outcomes.

Run `python -m backend.validate --model` in the configured environment to reproduce the second row. Small numerical differences may occur across numerical libraries. Before using a risk threshold, I would test dispatch-history features available at prediction time and check calibration by region.

## Customer and seller analysis

The rebuilt RFM report uses recency in days since the last delivered order's purchase, frequency of delivered orders and total delivered booking value per buyer. It uses the last purchase date in the extract as the reference. Buyers beyond 180 days are inactive. Other buyers below median spend are regular. Those at or above the median are loyal if they ordered repeatedly and high value otherwise.

A multi-seller order counts once per participating seller, and each seller receives only their share of the lines. The rebuilt flagging rules require at least 30 observations for the relevant metric. They flag sellers with at least 10% late deliveries or at least 2% cancellations. These are review thresholds, and the data cannot establish fault.

## Forecasts and scenarios

The public workbench can carry forward a value or use a two-month average and a growth assumption. The rebuilt [historical replay](../backend/trend.py) uses the previous calendar month as a naive forecast. It omits an incomplete final month and skips gaps when scoring. Sparse periods, especially at extract boundaries, can still skew error estimates. The interval is one mean absolute error on either side of the estimate.

The [scenario engine](../backend/scenarios.py) multiplies order count by average order value and the retained fraction after cancellations. The local optimiser compares the baseline with the submitted alternatives, applies constraints and returns tied winners when appropriate. The public version compares the two plans entered in the browser. No action is executed.

## Text-to-SQL and evaluation

The public **Verify** screen shows [five saved runs](../frontend/showcase/evidence.json) of one top-category question. The sample is too narrow to establish an accuracy or speed advantage across tasks.

The rebuilt [analyst](../backend/analyst.py) sends a question and the schema of three identifier-free reporting tables to Groq only when live access is enabled. It keeps result rows local. A separate read-only SQLite connection enforces allowed tables and functions, a time budget and a row cap. Generated queries can still be logically wrong. Inspect the displayed SQL and check status filters, units and denominators.

The [rebuilt benchmark](../backend/benchmark.py) compares returned values with local reference queries in row and column order, ignoring aliases. It stores only new runs in a local history database. [Tests](../tests/test_backend.py) use a mock Groq provider to exercise the transport and comparison logic. Those tests measure application behaviour and provide no additional evidence of model accuracy.
