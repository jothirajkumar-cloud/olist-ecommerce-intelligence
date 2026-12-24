# Olist E-Commerce Intelligence

**Can deliveries keep up with a sales surge?** I built an interactive dashboard to help a marketplace manager decide whether to expand a promotion or first check delivery capacity.

[**Open the live demo**](https://olist-ecommerce-intelligence.netlify.app/) · [Watch the 93-second walkthrough](docs/Olist-Demo.mp4?raw=1) · [Screenshots](#screenshots) · [Run locally](#run-locally)

The public demo opens without a login or API key. Start with **Case Study**, then open **Detect → Examples** and choose the October–November comparison.

[![Sales Atlas highlighting São Paulo and its share of gross bookings](docs/screenshots/atlas.png)](https://olist-ecommerce-intelligence.netlify.app/#atlas)

## The problem

An order total alone cannot tell a manager where growth came from, whether customers bought more expensive baskets, or whether delivery performance slipped. I connected those questions in one workflow so a manager can inspect the evidence, compare plans and record a decision.

## Key findings

I analysed **99,441 orders** from the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce), covering 2016–2018. The extract includes **93,358 buyers with delivered orders** and **3,095 sellers** represented on item lines.

| Business question | Evidence | Decision it informs |
| --- | --- | --- |
| Where are bookings concentrated? | São Paulo, Rio de Janeiro and Minas Gerais accounted for **62.5%** of gross bookings. São Paulo alone contributed **37.4%**. | Start a capacity review in the markets with the most exposure. |
| What drove November 2017 growth? | Orders rose from **4,631 to 7,544** compared with October, up **62.9%**. Gross bookings rose **53.27%**, while average order value fell. | Plan for more parcels even if the average basket is smaller. |
| Did service keep pace? | The late delivery rate rose from **5.29% to 14.31%** of measured deliveries. | Check seller dispatch and carrier performance before expanding the promotion. |

**How I counted.** Gross bookings total **R$15,843,553.24**. I summed item prices and freight across all order statuses, including cancellations and unavailable orders. Payment totals are tracked separately. Each order counts once, even when it has several items or payments. I grouped orders by purchase month. For the two months shown above, all orders with both delivery timestamps had a delivered status.

[State aggregates](frontend/showcase/states.json) · [Monthly evidence and saved model runs](frontend/showcase/evidence.json) · [Reproduce the checks](docs/LOCAL.md#validate-the-data)

## Ten workspaces

| Workspace | What you can do in the public demo |
| --- | --- |
| [Case Study](https://olist-ecommerce-intelligence.netlify.app/#case-study) | Read the business question, findings, data definitions and limitations. |
| [Sales Atlas](https://olist-ecommerce-intelligence.netlify.app/#atlas) | Compare bookings, orders and customers across 27 Brazilian destinations on an interactive map. |
| [Detect](https://olist-ecommerce-intelligence.netlify.app/#detect) | Compare monthly sales and delivery metrics, or enter two values to measure a change. |
| [Ask](https://olist-ecommerce-intelligence.netlify.app/#ask) | Type a supported question, inspect a saved answer and expand its generated SQL where available. |
| [Investigate](https://olist-ecommerce-intelligence.netlify.app/#investigate) | Separate the effect of order volume from basket value. Explore customer segments, seller performance and delivery risk. |
| [Predict](https://olist-ecommerce-intelligence.netlify.app/#predict) | Estimate next month's orders or bookings from recent values and a growth assumption. |
| [Simulate](https://olist-ecommerce-intelligence.netlify.app/#simulate) | Enter orders, average order value and a cancellation rate to estimate retained bookings. |
| [Optimize](https://olist-ecommerce-intelligence.netlify.app/#optimize) | Rank two plans by retained bookings or cancellations under a chosen cancellation limit. |
| [Verify](https://olist-ecommerce-intelligence.netlify.app/#verify) | Compare saved GPT-OSS runs by accuracy, latency and token use, or check a calculation against a reference. |
| [Remember](https://olist-ecommerce-intelligence.netlify.app/#remember) | Save a decision in the current session and replay a capacity choice against past demand. |

**Try a scenario.** In **Simulate**, keep BRL selected and open the first example. With 8,000 orders averaging R$150 and 2% cancelled, the estimate is **R$1,176,000**. Change a single input and run it again. This is a hypothetical plan, separate from the historical findings.

## Architecture

The project has two entry points. They share the React components for the atlas and use different data sources.

| | Public portfolio | Local research workspace |
| --- | --- | --- |
| Entry point | [Self-contained HTML](index.html) built from [showcase](frontend/showcase) | [React client](frontend/src) served by [run_private.py](run_private.py) |
| Data | Published aggregates, saved answers and browser calculations | [CSV importer](src/etl/build_db.py) → SQLite → [FastAPI endpoints](src/api/main.py) |
| Questions | Supported prompts and saved SQL examples | Optional Groq Text-to-SQL over restricted reporting tables |
| State | In-memory decisions and a browser currency preference | Local sign-in, a SQLite decision log and a JSON file for benchmark runs |

**Follow a question through the code.** The [Ask endpoint](src/api/routers/analyst.py) passes a question to the [Text-to-SQL pipeline](src/llm/pipeline.py). The [SQL validator](src/security/sql_validator.py) checks the generated query before the [SQLite reader](src/db/connection.py) runs it. The [React client](frontend/src/service.ts) displays the result using the [API contract](frontend/openapi.json).

### How I checked the AI features

- **Text-to-SQL.** With live mode enabled, the local analyst sends the question and schema to Groq. SQLite runs the validated query locally. Groq can receive the SQL and up to 25 result rows to write the explanation. The interface shows the generated SQL for review.
- **Model evaluation.** GPT-OSS 20B and 120B answered the same category-ranking question in five saved trials. All five matched the reference. Mean latency was **6.43 s** across three 20B runs and **5.87 s** across two 120B runs. A single repeated question cannot establish which model is more accurate across different tasks. The [evaluation set](src/eval/benchmark_questions.json) contains 15 questions with reference SQL.
- **Delivery risk.** On 18,603 measured orders, the [regional model](src/intelligence/prediction.py) scored **0.053066** against **0.052538** for the overall late-rate baseline. A lower Brier score is better, so I would keep the baseline. [See the time split and both alternatives](docs/METHODS.md#delivery-risk).

## Tech stack

| Area | Technology | Role |
| --- | --- | --- |
| Interface | React, TypeScript, Vite | Workspaces, typed inputs, public and private builds |
| Visualisation | SVG, Recharts, CSS | Brazil map, comparisons and interactive charts |
| Local server | Python, FastAPI, Uvicorn | Reporting API, scenario validation and local sessions |
| Data | SQL, SQLite, pandas, NumPy | Order-level aggregation, reconciliation, decision history |
| Language models | Groq API, GPT-OSS 20B and 120B | Optional SQL generation and reference-answer evaluation |
| Delivery risk | Empirical regional rates and smoothed state estimates | Chronological validation and Brier score comparison |
| Customer analytics | RFM | Group buyers by recency, frequency and monetary value |
| Testing | Vitest, Testing Library, pytest, unittest | UI behaviour, calculation checks and API contracts |
| Hosting | Netlify | Static public dashboard |

## Run locally

**Fastest route** — Download and extract this repository. Double-click the root [`index.html`](index.html). It contains the dashboard, assets and saved evidence. No installation is needed.

**Rebuild the public app** — With Node.js and npm installed, run these commands from the repository root. I tested with Node.js 24.

```sh
cd frontend
npm ci
npm run showcase
npm test
npm run test:demo
cd ..
```

Open the regenerated root `index.html`. In Windows PowerShell, `npm.cmd` works if script execution is restricted.

**Run the Python preview** — With Python 3.12 installed, run the following from the root in Windows PowerShell.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m portal.preview
```

Open [the local demo](http://127.0.0.1:8000/) or inspect the [aggregate snapshot](http://127.0.0.1:8000/api/snapshot). Stop the process with **Ctrl+C**.

For the full local workspace, follow [Local setup](docs/LOCAL.md) to import the dataset, validate it, build the private UI, run the Python tests and optionally enable Groq. The ZIP excludes raw data, secrets and generated databases.

## Screenshots

These captures show the current public build. Click an image to enlarge it.

| Case Study | Sales Atlas |
| --- | --- |
| [![Case study showing the change in late deliveries](docs/screenshots/case-study.png)](docs/screenshots/case-study.png) | [![São Paulo and state navigation](docs/screenshots/atlas.png)](docs/screenshots/atlas.png) |
| **Ask** | **Verify** |
| [![Saved answer with its generated SQL expanded](docs/screenshots/ask.png)](docs/screenshots/ask.png) | [![Comparison of two GPT-OSS models on the same question](docs/screenshots/verify.png)](docs/screenshots/verify.png) |

## Demo video

[Watch or download the MP4](docs/Olist-Demo.mp4?raw=1) · [Read the chapter guide](docs/DEMO.md)

The walkthrough starts with the case study, shows how to inspect generated SQL, and compares two plans. Try the same examples in the [Netlify demo](https://olist-ecommerce-intelligence.netlify.app/).

## Honest limitations

- The public dashboard uses historical 2016–2018 data, predefined question handling and browser calculations. It makes no live AI calls.
- The local forecast uses a trailing three-month average and omits seasonality. Scenarios use the assumptions you enter. Neither establishes what caused the observed change.
- Both delivery-risk alternatives performed worse than the overall training rate on the held-out months. These figures describe historical cohorts.
- BRL is the source currency. INR and USD displays use fixed indicative rates. They do not track exchange markets.
- The public case study labels additional findings from my separate analysis. See [Methods and evidence](docs/METHODS.md) for what the repository independently checks.

**Next experiment** — Test whether dispatch history available at prediction time improves delivery-risk calibration, then compare the forecast against seasonal baselines on complete months.

## Author and credits

**Built by Jothi Rajkumar** · B.Tech Computer Science and Engineering (AI & ML)

[GitHub](https://github.com/jothirajkumar-cloud) · [LinkedIn](https://www.linkedin.com/in/jothi-rajkumar-a2352b348)

[Code licence](LICENSE) · [Olist dataset](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) · [Map and font credits](frontend/src/sales-atlas/CREDITS.md)

The code is available under the MIT licence. The Olist data and adapted aggregates retain their separate [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/) licence.
