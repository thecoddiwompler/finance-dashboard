# CLAUDE.md

A personal finance dashboard. It reads standard CSV files for mutual funds, stocks, NPS, EPF, PPF,
FDs, gold, jewellery, cash and other assets, and serves a dashboard of financial-health metrics. It
runs locally only.

## Privacy rules (these come first)

- Personal data lives only in the **data folder**: by default `~/Documents/finance-data`, overridden by
  `FINANCE_DATA_DIR` or `--data-dir`. It never goes in this repo. `config.data_paths()` refuses a data
  folder inside the repo.
- Never copy anything from the data folder into code, tests, docs, fixtures or commit messages. That
  covers standard files, statements, ledger JSON, price caches, names, amounts, fund lists, PAN, PRAN,
  UAN, folio numbers and member IDs. Tests use made-up numbers only.
- `tests/test_privacy.py` fails if a `.pdf/.csv/.tsv/.xls/.xlsx/.json` file, or a `statements/` or
  `ledger/` folder, appears in the repo. Keep it passing; `.gitignore` is only the second line of defence.
- The server binds to `127.0.0.1` only. Don't add options that expose it to the network.
- Standard files carry transactions only, never identity: no PAN, name, DOB, UAN, PRAN, folio numbers
  or member IDs.
- Personal choices that change the numbers go in `<data>/settings.toml`, read by
  `config.load_settings`. Today that is just `tax.new_regime_from`. Don't hard-code them, and don't
  put them in browser storage. Add a new setting to `Settings`, `SETTINGS_TEMPLATE` and the README's
  Settings section together.

## The standard format (the one input)

The app reads **only** `<data>/standard/<key>/FY2024-25.csv`: one file per instrument per financial
year. `importers/base.py` enforces the rules:
- The header is exactly the importer's `columns`.
- An importer with `parts` (jewellery) has a sub-folder per part instead, `standard/jewellery/gold/`,
  each with its own columns. Use `layout()`, `columns_for(path)` and `template(part)`, never `columns`
  directly. Rows know their part from `row.path.parent.name`.
- Files are named by FY.
- Dates are ISO, and every row's `date_column` falls inside the file's FY.
- Rows replay in file order within a day.

Statements in any other shape (CAS PDFs, EPFO passbooks, NPS CRA CSVs, broker tradebooks) are
converted into standard files with a one-off script. **Don't add raw-format parsers or conversion
scripts to the repo**: convert outside it and keep only the standard files. When converting:
- Keep every money row and source detail (descriptions, IDs, wages, balances).
- Drop identity fields.
- Cross-check the output against the source's own totals or balances.
- Run the data-folder test.

## Commands

```bash
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt
python -m pytest                                          # fast, offline, synthetic data only
FINANCE_CHECK_DATA=1 python -m pytest tests/test_data_folder.py   # checks the real data folder
python -m finance init                 # data folder, settings.toml if missing, an empty current-FY file per empty instrument
python -m finance import [key ...]     # standard/ → ledger/
python -m finance status               # files per instrument, and whether they changed since import
python -m finance serve [--port 5000]  # http://127.0.0.1:5000 (macOS AirPlay often holds 5000)
```

## Architecture

```
<data>/standard/<key>/FY….csv  →  finance/importers/  →  <data>/ledger/<key>.json
                                                             ↓ ledger.load()
                          finance/instruments/ (behaviour)  →  finance/analytics.py  →  /api/portfolio  →  web/static/app.js
```

- `finance/models.py`: `Txn`, `Record` (one instrument as stored in the ledger), `Lot`, `Realized`, and
  the enums `TxnType`, `AssetClass`, `Liquidity`, `TaxClass`.
- `finance/instruments/base.py`: the two valuation models.
  - `UnitHolding`: FIFO lots, units × price, capital gains on each sale.
  - `BalanceAccount`: a rupee balance from recorded snapshots plus later entries.
  - Subclasses (`MutualFund`, `Stock`, `NPSScheme`, `EPF`, `PPF`, `FixedDeposit`, `Gold`, `Jewellery`, `Cash`,
    `OtherAsset`) set asset class, liquidity, tax class, deductions and price feed.
  - Each is registered in `instruments/__init__.py`. That dict's order is the dashboard's grouping order.
- `finance/importers/`: one `CsvImporter` per instrument, listed in `IMPORTERS`.
  - Each declares `key` (folder and ledger name), `columns` (the standard header) and `date_column`.
  - `build(rows, warnings)` turns validated rows into Records.
  - Balance rows (`balance_units`, NPS `BALANCE`, EPF opening/closing) are checked against running
    totals; disagreements become warnings.
- `finance/ledger.py`: writes and reads the ledger. It fingerprints the standard files so stale
  imports show up on the dashboard. `load` also runs `carry_switch_costs` across the holdings.
- `finance/export.py`: the header's download button (`/api/export`). It returns `analyze()`'s output
  minus local paths, plus `CONVENTIONS`, a plain guide to the fields for an LLM. Update
  `CONVENTIONS` when a field's meaning changes.
- `finance/report.py`: writes `<data>/last-transactions.md`, the latest entry per instrument. It runs
  after `import` and when `serve` starts. It goes in the data folder only, because it holds your
  data.
- `finance/config.py`: data paths, and `settings.toml` (`Settings`, `load_settings`).
  `analytics.analyze` takes the settings.
- `finance/analytics.py`: every number on the dashboard.
- `finance/tax.py`: Indian capital-gains rules. Re-check them after each Budget.
- `finance/prices.py`: price feeds, cached in the data folder.
  - Mutual funds: AMFI's daily `NAVAll.txt`, one file for every fund, kept in the price cache as
    `amfi_NAVAll_<NAV date>.txt`.
    - Once the cached file has today's NAVs it's used as is. Before that, refresh asks AMFI whether
      the file changed (If-Modified-Since), so an unchanged file downloads nothing.
    - A new file replaces the old one, and each fund's history gains that day's NAV.
    - mfapi.in only fills in a fund's past, once (the `history` flag in its cache file).
    - The feed kind is still `mfapi`, keyed by the AMFI scheme code, so ledgers and caches carry over.
  - Yahoo Finance for NSE/BSE.
  - IBJA for gold, silver and platinum ₹/g by fineness, read from the ibjarates.com page.
    - The recent-days table is read by its column headings.
    - A fineness IBJA doesn't quote is scaled from 999.
    - `refresh` merges into the cache, so its short window accumulates.
- `finance/web/`: a Flask app factory, `templates/index.html`, and `static/app.js` (vanilla JS plus
  Chart.js 4.4.1 from cdnjs) with `static/style.css`.
  - The page has an Overview tab (the whole portfolio) and one tab per entry in `by_kind`, routed by
    the URL hash (`#mutual_fund`). A tab exists for every type with any history, open or closed.
  - Both pages share renderers that take an id prefix: `''` for the overview, `'k-'` for the
    instrument page, which is filled in for whichever tab is open.
  - `analytics._by_kind` computes each tab's numbers: summary, timeline, monthly flows, mixes and
    `by_fy`. Per-type values add up to the portfolio's.

## Conventions

- `Txn.amount` is always positive; `type` gives the direction. For cash flows, negative means money you
  put in.
- `Instrument.external` holds flows that cross the portfolio boundary, so switches and transfers are
  excluded. `analytics.net_daily` nets them per day within each type, so a same-day sell-and-rebuy
  (tax harvesting) doesn't count as new money. Types aren't netted against each other, so the
  portfolio's money in and out are the sum of the tabs'.
- `Cash` counts towards net worth and liquidity, but not towards returns, XIRR or the growth timeline
  (`counts_in_returns = False`).
- In a `BalanceAccount`, a valuation dated before any entry is an opening balance and counts as money
  in. Later valuations represent growth.
- NPS charges cancel units (`NPSScheme._charge`). They are not cash paid on top.
- `switches_carry_cost` (NPS, EPF, PPF): a `SWITCH_OUT` isn't a sale.
  - It books no `Realized`; it records `moved_out` instead.
  - `instruments.carry_switch_costs` matches switch-outs to switch-ins of the same type by date, in
    either order, and sets each switch-in's carried cost (`Instrument.carried`). It repeats until the
    costs settle, because chains of switches carry cost along.
  - Mutual fund switches are sales and keep booking gains.
- Tax saving: each instrument's `deductions()` names a section (`80C`, `80CCD(1)`, `80CCD(2)`).
  `tax.allowed` and `tax.regime`, with the settings, decide what each year counts.
- Yahoo prices are adjusted for splits *and* bonuses, but its event list misses bonuses. So
  `Stock.use_price_feed` infers each trade's factor from its price against that day's adjusted close.
- Frontend:
  - Build DOM with the `h()` helper and `textContent`, never `innerHTML` with data.
  - Colours come from the CSS tokens. `--s1…--s5` is a validated palette order. Each asset class has
    a fixed colour. Status colours are reserved for health signals.
  - Every chart has a "View as table" twin.
  - Dark-theme tokens appear twice in `style.css` (the media query and `[data-theme="dark"]`); keep
    both in sync.
- Python 3.11+ (StrEnum). Match the existing style: a docstring or comment says *why*, and there's no
  narration.

## Adding an instrument type or a column

1. **Behaviour:** subclass `UnitHolding` or `BalanceAccount` in `finance/instruments/`.
   - Set `kind`, `label` and the defaults.
   - Override `tax_class`, `liquidity`, `deductions()` and `note()` as needed.
   - Register it in `INSTRUMENT_TYPES`.
2. **Standard format:** add a `CsvImporter` with its `columns` and register it in `IMPORTERS`.
   - Changing an existing header breaks every file of that instrument.
   - When you do, migrate the data folder's files in the same step, outside the repo, and re-run the
     data-folder test.
3. Add tests with made-up rows in `tests/test_importers.py` (use the `write_rows` fixture) and
   `tests/test_instruments.py`.
4. Document the format in README.md.

## Checking UI changes without personal data

```bash
python -m finance --data-dir /tmp/demo init
# fill /tmp/demo/standard/*/FY….csv with made-up rows
python -m finance --data-dir /tmp/demo import
python -m finance --data-dir /tmp/demo serve --port 5001
```
