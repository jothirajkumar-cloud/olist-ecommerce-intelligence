# Methods and evidence

[Project overview](../README.md) · [Local setup](LOCAL.md)

## Two ways to explore the same business question

The Netlify portfolio loads saved aggregates and performs local browser calculations. The signed-in React workspace uses the [FastAPI service](../src/api/main.py) and [API contract](../frontend/openapi.json) to query a local Olist database. Live runs have their own local history.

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
| Gross bookings | Sum item price plus freight per order and round to two decimals. Public aggregates use integer centavos. An order without lines contributes zero bookings and still counts as an order. This measure is different from cash received, recognised revenue or profit. |
| Delivered bookings | Apply the delivered-status filter to the same money calculation. This explains why Ask can return a lower number than Detect. |
| Geography | Attribute each order to the customer's state, including the Federal District. Rank by bookings before calculating market share. |
| Late rate | For the monthly chart, divide late arrivals by orders with both actual and estimated arrival timestamps. Compare full timestamps including the time of day. The SQL flag depends on those dates, so a status filter is a separate choice. |
| Buyers | Group by `customer_unique_id`. RFM uses buyers with delivered orders. A buyer can appear in more than one state, so summing state buyer counts can overcount people. |

### The promotion decision

| Purchase month | Orders | Gross bookings | Measured deliveries | Late | Late rate |
| --- | ---: | ---: | ---: | ---: | ---: |
| October 2017 | 4,631 | R$769,312.37 | 4,478 | 237 | 5.29% |
| November 2017 | 7,544 | R$1,179,143.77 | 7,288 | 1,043 | 14.31% |

November gross bookings increased by **R$409,831.40**. The comparison attributes the effect of volume to the change in orders multiplied by the earlier average order value. The remaining change captures the shift in average order value at the new volume. This is an accounting decomposition. It cannot establish which operational change caused the delays.

The saved Ask example counts only delivered orders. For November 2017 that yields **R$1,153,364.20**. The difference from gross bookings comes from the status filter.

### Reproducibility

The [validator](../src/etl/validate_raw.py) checks nine CSVs and their key relationships. The [importer](../src/etl/build_db.py) groups geolocation rows by postal prefix and keeps one review per review ID and order ID pair. Missing arrival dates stay unmeasured. Two product categories in this extract lack English translations. The category benchmark falls back to the original name or an uncategorised label.

The [order summary](../src/db/schema.py) aggregates items, payments and reviews separately before joining them. This prevents an order with multiple payments from multiplying its item totals. The private API field `net_product_sales_brl` represents the subtotal of item prices.

The [integration checks](../portal/test_integration.py) compare all 27 destinations against [the atlas](../frontend/showcase/states.json), both highlighted months and the November delivered total against [the saved evidence](../frontend/showcase/evidence.json), and delivery scores against the published values. Additional findings marked as separate analysis in Case Study fall outside these checks.

## Delivery risk

The [delivery model](../src/intelligence/prediction.py) estimates the chance of a late arrival. The Brier score averages the squared differences between predicted probabilities and actual outcomes. Lower scores indicate smaller errors.

The split starts on 1 June 2018. Training uses only deliveries observed before that date. Validation covers purchases from June through August 2018. The last two purchase months are held back because the extract is sparse. Of the validation orders, 18,603 had measurable outcomes and 368 did not. Results refer to orders with observed delivery outcomes.

| Approach | Brier score |
| --- | ---: |
| Overall late rate in training | 0.052538 |
| Late rate by customer region | 0.053066 |
| State and promised lead time in weeks | 0.053675 |

The regional model falls back to the training average for unseen regions. The state and lead-time model smooths sparse groups by adding the equivalent of 100 observations at the training average. Neither improved on the baseline. The regional Wilson intervals describe uncertainty in measured historical rates. [Saved scores](../frontend/showcase/dataModel.ts) match these results to six decimals.

## Customer and seller analysis

[Customer segmentation](../src/intelligence/profiles.py) uses delivered orders per unique buyer. Recency is measured against the latest purchase date in the extract. Buyers inactive for more than 180 days form the inactive group. Among the rest, buyers at or above median spend are loyal if they ordered at least twice and high value otherwise. The remaining buyers are regular.

The seller report excludes the last two sparse purchase months. Each seller receives their own item value and freight. Shared orders count once per participating seller. The report flags a late rate of at least 10% or cancellations of at least 2% with 30 or more respective observations. These flags suggest where to investigate. They cannot establish fault.

## Forecasts and scenarios

The public workbench lets visitors apply a growth assumption to a recent value or a two-month average. The local [forecast](../src/intelligence/prediction.py) uses a trailing three-month mean. It requires nine consecutive observed months after excluding the final two months. It compares mean absolute error with the previous-month baseline in up to twelve rolling tests. Bands use the largest observed absolute error and carry no coverage guarantee.

[Historical replay](../src/intelligence/replay.py) freezes the preceding three complete months before looking up the target month. The [simulator](../src/intelligence/simulation.py) multiplies orders by average order value and the retained fraction. The [optimiser](../src/intelligence/decisions.py) evaluates the baseline and submitted options under user constraints. It reports all tied winners and leaves the decision to the user.

## Text-to-SQL and evaluation

The public **Verify** screen shows five saved GPT-OSS runs on the same category-ranking question. Those runs establish repeatability only for that question. The [15 reference queries](../src/eval/benchmark_questions.json) can be tested locally without calling Groq.

When the owner enables live access, [Ask](../src/llm/pipeline.py) sends the question and schema to Groq. A [validator](../src/security/sql_validator.py) and a [read-only SQLite connection](../src/db/connection.py) restrict query execution. The pipeline may request one correction using the SQL and error details. For explanations Groq can receive the question, SQL and up to 25 result rows. Check filters, units and denominators before relying on an answer.

The [evaluation runner](../src/eval/runner.py) compares result values independently of column aliases. It normalises case and whitespace, rounds floats to two decimals and respects each question’s ordering rule. A partial match permits extra columns if all reference values are present in each corresponding row. The correctness metric includes exact and partial matches. Reference-query failures are tracked separately.

[Offline tests](../tests/test_milestone3_offline.py) use test doubles to check the analyst and model comparison. They do not measure live model accuracy.
