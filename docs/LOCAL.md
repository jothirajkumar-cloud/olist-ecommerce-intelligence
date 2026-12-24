# Run the project locally

[Project overview](../README.md) · [Methods and evidence](METHODS.md)

The [public demo](https://olist-ecommerce-intelligence.netlify.app/) is ready to explore. You can also open the root `index.html` directly. The local workspace adds sign-in, a SQLite database and optional Groq access. The instructions below use Windows PowerShell and start in the project root, alongside `run_private.py`.

## Install the tools

I tested the project with Python 3.12 and Node.js 24. The public interface lives in `frontend/showcase`. The signed-in dashboard lives in `frontend/src`. Both use the same npm lockfile.

```powershell
py -3.12 -m venv .venv
$py = "$PWD\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
Set-Location frontend
npm.cmd ci
npm.cmd run showcase
npm.cmd test
npm.cmd run test:demo
Set-Location ..
```

The showcase build regenerates the root `index.html`. To serve it through Python, run `& $py -m portal.preview`. Open [the preview](http://127.0.0.1:8000/) or its [saved inputs](http://127.0.0.1:8000/api/snapshot). Press **Ctrl+C** to stop.

## Build the signed-in interface

```powershell
Set-Location frontend
$env:VITE_PRIVATE_MODE = "true"
npm.cmd run build
Remove-Item Env:VITE_PRIVATE_MODE
Set-Location ..
```

The private build goes to `frontend/dist`. To try sign-in and the atlas before importing any data, run `& $py run_private.py --sample`. Only the saved atlas is available in this mode. Stop the process with **Ctrl+C** before starting a full session.

## Import the Olist CSV files

Get the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce). Extract all nine CSV files into `data/raw` under the project root. Keep their original names.

| File | Purpose |
| --- | --- |
| `olist_customers_dataset.csv` | Connect customer IDs to unique buyers and destinations |
| `olist_orders_dataset.csv` | Order status, purchase time and delivery dates |
| `olist_order_items_dataset.csv` | Item price, freight and seller participation |
| `olist_order_payments_dataset.csv` | Payment amounts and payment methods |
| `olist_order_reviews_dataset.csv` | Review scores, comments and timestamps |
| `olist_products_dataset.csv` | Product attributes and categories |
| `product_category_name_translation.csv` | English category labels where available |
| `olist_sellers_dataset.csv` | Seller locations |
| `olist_geolocation_dataset.csv` | Location aggregates by postcode prefix |

```powershell
& $py -m src.etl.validate_raw
& $py -m src.etl.build_db
```

The importer validates the input and builds `data/processed/olist.db`. A successful rebuild replaces that file. Stop the local server before reimporting. Keep the data directory out of Git. The database includes review text.

## Validate the data

```powershell
& $py -m pytest -q tests portal
```

[Backend tests](../tests) exercise ETL, SQL access, reporting, scenarios, agent logic and evaluation. [Integration tests](../portal/test_integration.py) check the API paths, the saved dashboard figures, the delivery scores and all 15 reference queries. The tests use offline model substitutes. Tests requiring the Olist database skip until you build it. Build the private frontend before running the portal tests.

## Start the private dashboard

```powershell
& $py run_private.py
```

Open [the local dashboard](http://127.0.0.1:8001/detect) on this computer and keep PowerShell open. On first launch, choose a username and a unique passphrase of 15–256 characters. The portal uses the local owner record at `%LOCALAPPDATA%\ECommerceAtlas\owner-v1.json` on Windows. If you used this portal before, sign in with your existing account. Press **Ctrl+C** to stop.

The launcher loads [the FastAPI app](../src/api/main.py) and serves it behind the [local sign-in layer](../portal/access.py). The default launcher disables Groq even if an environment key exists. Local analytics and scenarios work offline. The private decision log goes to `data/decisions.sqlite3`. Live evaluation results go to `data/processed/eval_history.json`. The five saved public examples stay separate.

## Optional Groq access

Only enable this mode if you intend to use Groq. Check your [plan](https://console.groq.com/settings/billing/plans) and [limits](https://console.groq.com/settings/limits) first. A single question can trigger several requests and incur charges.

```powershell
& $py run_private.py --enable-groq
```

The launcher accepts a process environment variable named `GROQ_API_KEY` or prompts you privately. Keep keys out of commands, browser code, screenshots and Git. The app checks the available models. Live queries may send Groq your question, the schema, SQL, error details for a repair and up to 25 result rows for the answer. Use only data appropriate for that service. The optional agent planner also needs `COMMERCEIQ_GROQ_PLANNING=1`. The local launcher is for one user on loopback. Keep it off the public internet.

## macOS and Linux

Place all nine CSVs in `data/raw`. From the project root run the following commands.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cd frontend
npm ci
npm run showcase
npm test
npm run test:demo
VITE_PRIVATE_MODE=true npm run build
cd ..
.venv/bin/python -m src.etl.validate_raw
.venv/bin/python -m src.etl.build_db
.venv/bin/python -m pytest -q tests portal
.venv/bin/python run_private.py
```

## Troubleshooting

- In a new PowerShell window, go to the project root and set `$py = "$PWD\.venv\Scripts\python.exe"` again.
- If the dashboard cannot find the frontend, rebuild it with `VITE_PRIVATE_MODE=true`.
- If the database is missing, check the CSV filenames and run the import from the project root.
- A loopback link opens on the device running the server. Share the [Netlify demo](https://olist-ecommerce-intelligence.netlify.app/) with visitors.
