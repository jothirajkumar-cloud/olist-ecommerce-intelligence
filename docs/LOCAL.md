# Run the project locally

[Project overview](../README.md) · [Methods and evidence](METHODS.md)

Use the root folder containing `README.md`, `index.html`, `backend` and `frontend`. The public and private interfaces are separate builds.

| Goal | Start here | Requirements |
| --- | --- | --- |
| Try the public dashboard | Open the root `index.html` in a browser | No installation |
| Rebuild the public dashboard | Run `npm run showcase` in `frontend` | Node.js and npm |
| Serve the public dashboard and its snapshot | Run `python -m backend` in the Python environment | Python packages |
| Open the local, signed-in dashboard | Run `python run_private.py` after the steps below | Python packages, built private UI and Olist CSV import |

## Install the tools

These steps were tested using Python 3.12 and Node.js 24. The examples use Windows PowerShell. Commands assume you start in the extracted project root.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Set-Location frontend
npm.cmd ci
npm.cmd run showcase
npm.cmd test
npm.cmd run test:demo
Set-Location ..
```

The root `index.html` is the generated public portfolio. `frontend/index.html` is the input to the private React build.

## Build the signed-in interface

```powershell
Set-Location frontend
$env:VITE_PRIVATE_MODE = "true"
npm.cmd run build
Remove-Item Env:VITE_PRIVATE_MODE
Set-Location ..
```

This builds `frontend/dist`. Keep it local. To try just the atlas and the sign-in flow before importing data, run `.\.venv\Scripts\python.exe run_private.py --sample`. Stop the server with **Ctrl+C** before starting another mode.

## Import the Olist CSV files

1. Get the [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce). Follow the dataset's licence and access terms.
2. Create `data/raw` under the project root. Extract the CSV files there. Keep the original filenames. The importer reads the following tables.

| File | Purpose |
| --- | --- |
| `olist_customers_dataset.csv` | Map order-specific customer keys to unique buyers and states. |
| `olist_orders_dataset.csv` | Status, purchase and delivery timestamps. |
| `olist_order_items_dataset.csv` | Item price, freight and participating sellers. |
| `olist_products_dataset.csv` | Map products to categories. |
| `product_category_name_translation.csv` | Map category names to English where available. |
| `olist_order_payments_dataset.csv` | Analyse payment methods independently of bookings. |
| `olist_order_reviews_dataset.csv` | Review scores. Review text is excluded. |

The importer obtains seller IDs from item lines and state codes from customers. It does not require the seller-location or geolocation files.

```powershell
.\.venv\Scripts\python.exe -m backend.ingest
```

If the CSV files are elsewhere, supply the directory after `backend.ingest` in quotes. The importer writes `data/processed/olist.sqlite` after the checks succeed. A successful reimport replaces that database. Local history is stored separately in `data/processed/local-history.sqlite`.

## Validate the data

```powershell
.\.venv\Scripts\python.exe -m backend.validate --model
```

The validator compares all state totals, state-level orders and buyer counts, October and November 2017 order metrics, and November delivered bookings to the bundled evidence. It exits with an error on a mismatch. The optional `--model` flag fits and scores the rebuilt risk model locally.

## Start the private dashboard

```powershell
.\.venv\Scripts\python.exe run_private.py
```

- Open [the private dashboard](http://127.0.0.1:8001/detect) on the same computer. Leave the terminal open. The public Netlify site is independent.
- On first use the terminal prompts you to create a local username and passphrase. Use a unique passphrase. A previous installation of the local portal may already have an account in `%LOCALAPPDATA%\ECommerceAtlas\owner-v1.json`. On systems without `LOCALAPPDATA` the portal uses `~/.local/share/ECommerceAtlas/owner-v1.json`.
- The default mode uses local SQL and calculations. Ask and new live benchmarks require explicit Groq opt-in. Stop with **Ctrl+C**.

## Optional Groq access

Only use this mode if you intend to send questions and the reporting schema to Groq. Check your account's [plan](https://console.groq.com/settings/billing/plans) and [limits](https://console.groq.com/settings/limits) first. Requests can incur charges.

```powershell
.\.venv\Scripts\python.exe run_private.py --enable-groq
```

Use the hidden terminal prompt for your key. The opt-in launcher also accepts a pre-existing `GROQ_API_KEY` environment variable. Keep secrets out of browser code, screenshots, command history, configuration files and Git. The model list depends on current account access. Choose one supported model and one question for an initial test. Review the generated SQL and returned rows before relying on an answer.

The test suite uses a mock provider. No paid inference is required to run the tests. This local application is for a single user on loopback. Do not expose the developer server to the internet.

## Run the Python tests

Build the private UI first for the portal tests. Both commands use temporary test storage and work without a Kaggle download or Groq key.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m unittest portal.test_access -v
```

## macOS and Linux

Run the following from the project root. For the full data workspace, place the CSVs in `data/raw` before the import command.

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
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python -m unittest portal.test_access -v
.venv/bin/python -m backend.ingest
.venv/bin/python -m backend.validate --model
.venv/bin/python run_private.py
```

## Troubleshooting

- **The browser asks for a login.** The public entry is the root `index.html` or [Netlify](https://olist-ecommerce-intelligence.netlify.app/). Port 8001 is the signed-in local workspace.
- **The private UI is missing.** Build it with `VITE_PRIVATE_MODE=true` set for that build and run the launcher again.
- **The database is missing.** Check the exact filenames under `data/raw`, then rerun the import.
- **The port is busy.** Return to the existing launcher. Stop it with **Ctrl+C** before restarting.
- **The file opens on a computer but not a phone.** A loopback address points to the device that opens it. Use the Netlify URL when sharing the public demo.
