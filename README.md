# Money dashboard

A private dashboard for all your investments, running on your own computer. It covers mutual funds,
stocks, NPS, EPF, PPF, fixed deposits, gold, jewellery, cash and anything else you own.

The **Overview** tab covers the whole portfolio:

- what everything is worth, split into money you put in, what it has earned and cash, and your
  annualised return (XIRR)
- a tile per instrument with its value, gain, XIRR and share, largest first, each opening its tab
- how you compare with Nifty 50 or a 7% FD on the same cash flows
- your allocation, and a health check of your habits
- capital gains for each financial year, and the tax-free long-term gains you can still book this year

Each instrument you have added gets **its own tab** (Mutual funds, Stocks & ETFs, NPS, EPF and so on)
with that instrument's value and return, its holdings, growth against Nifty 50 and a 7% FD, its mix by
category and provider, a year-by-year table (value, money in and out, interest, gains booked, tax saving), its
closed holdings and its transactions. Tabs have their own addresses, such as
`http://127.0.0.1:5000/#mutual_fund`, so you can bookmark one.

Nothing is uploaded anywhere: your files stay on your Mac, and the dashboard only opens in your own
browser.

To analyse your portfolio with an LLM or in a spreadsheet, click the **download button** at the top.
It saves everything the dashboard shows as one JSON file, `money-dashboard-<date>.json`: totals,
every holding, closed position and transaction, the yearly and tax figures, and the growth
timelines. A short guide at the top of the file explains the conventions, such as rupees, rates as
fractions and cash left out of returns, so an LLM reads the numbers correctly.

---

## How it works

```
 1. Your transactions live in          2. "import" checks and        3. "serve" shows the
    standard CSV files, one per   →       reads them             →     dashboard in your
    instrument and financial year                                      browser
```

The app reads **only** the standard files. Each instrument has one fixed set of columns, so a
file from any source looks the same once it's in the standard folder. Statements in other shapes
(CAS PDFs, EPFO passbooks, broker exports) are converted into the standard files first; the app
itself never reads them.

| Folder | What's in it | Goes to GitHub? |
|---|---|---|
| `~/Documents/finance-dashboard/` | The app's code (this repository) | Yes, it has no personal data |
| `~/Documents/finance-data/` | Your standard files, plus data the app generates from them | **Never** |

---

## Quick start

Run these in Terminal. Python 3.11 or newer is required (`python3 --version` shows yours).

```bash
# Once
cd ~/Documents/finance-dashboard
python3 -m venv .venv                  # skip if the .venv folder already exists
source .venv/bin/activate
pip install -r requirements.txt
python -m finance init                 # creates ~/Documents/finance-data/standard/ with empty files

# Whenever your files change
python -m finance import               # checks and reads every standard file

# To look at it
python -m finance serve                # then open http://127.0.0.1:5000 (Ctrl + C stops it)
```

Every time after that:

```bash
cd ~/Documents/finance-dashboard && source .venv/bin/activate
python -m finance import        # only if files changed
python -m finance serve         # add --port 5001 if 5000 is taken (macOS AirPlay uses it)
```

---

## Where the files live

```
~/Documents/finance-data/
├── standard/                     ← THE ONLY FILES THE APP READS
│   ├── mutual_funds/
│   │   ├── FY2023-24.csv
│   │   ├── FY2024-25.csv
│   │   └── FY2025-26.csv
│   ├── stocks/          (same pattern: one FY….csv per financial year)
│   ├── nps/  epf/  ppf/  fixed_deposits/  gold/  cash/  other/
│   ├── jewellery/       (a folder per metal, each with the same pattern)
│   │   ├── gold/        FY2024-25.csv  FY2025-26.csv …
│   │   ├── silver/  platinum/
│   │   └── other/       watches, diamonds, anything without a daily rate
├── settings.toml                 ← your settings, such as the year you moved to the new tax regime
├── last-transactions.md          ← written by the app: where each instrument's records stop
├── statements/                   ← your original downloads, kept for reference; never read
├── ledger/                       ← written by `import`; don't edit
└── cache/                        ← downloaded prices; safe to delete
```

The rules, which `import` enforces:

1. **One file per instrument per financial year**, named `FY2024-25.csv` (April 2024 – March 2025).
   Nothing else may sit in an instrument's folder. Jewellery has the files in its metal folders
   instead, and nothing but those folders in `jewellery/` itself.
2. **The header row is exactly the instrument's columns** (listed below), in that order. A file
   with only the header is fine: `init` creates one for the current year in each empty folder.
3. **Every row belongs to its file's financial year.** A row dated 2025-04-02 goes in
   `FY2025-26.csv`.
4. **Dates are `YYYY-MM-DD`.** Numbers are plain (`1234.50`); amounts and units are always
   positive, and the `type` column says which way the money moved.
5. **Rows are replayed in file order within a day**, so put a charge (stamp duty, STT) straight
   after the transaction it belongs to.

If a file breaks a rule, `import` stops and names the file, line and problem.

---

## Import and check

```bash
python -m finance import            # all instruments
python -m finance import stocks     # one: mutual_funds stocks nps epf ppf fixed_deposits gold jewellery cash other
python -m finance status            # which files are in each folder, and whether anything changed since
```

```
✓ Mutual funds: 6 holding(s), 214 transaction(s) from 4 file(s)
✓ EPF: 2 holding(s), 98 transaction(s) from 4 file(s)
    ! EPF · Example Ltd: closing balance on 2025-03-31 is 61,200 + 20,100, the entries add up to …
· Gold: no entries yet
Last transactions: ~/Documents/finance-data/last-transactions.md
```

`✓` read fine, `·` nothing to read yet, `!` worth a look, `✗` a file breaks the standard.

**Where your records stop.** `import`, and starting the dashboard, rewrite `last-transactions.md`
in the data folder. Check it before adding a new statement, so you know which date the new rows
start from. It has one row per instrument:
- **Last transaction:** the date, type, holding and amount of the latest transaction.
- **Records up to:** the latest date in your files, counting the balances and prices you recorded
  too, such as a statement's closing NAV.

| Instrument | Last transaction | Type | Holding | Amount | Records up to |
|---|---|---|---|---|---|
| Stocks & ETFs | 2025-03-03 | Sell (+1 more that day) | INFY | ₹16,500 | 2025-03-03 |
| Cash | 2025-06-30 | Balance | Savings | ₹1,20,000 | 2025-06-30 |

Cash has only balances, so its last balance is its last transaction.

Several standard formats include **balance rows** (a statement's unit balance, closing balance and
so on). `import` checks them against the transactions and tells you if they disagree, which catches
missing or mistyped rows.

To check your whole data folder against the standard, including that the dashboard's data is
exactly what your files say:

```bash
FINANCE_CHECK_DATA=1 python -m pytest tests/test_data_folder.py
```

---

## Standard formats

Columns marked **required** must be filled on every row. The others depend on the row's `type`, as
described below each table. Made-up examples follow each one.

### Mutual funds: `standard/mutual_funds/`

`date,type,isin,amfi_code,scheme,name,amc,plan,asset_class,category,units,price,amount,balance_units,note`

| Column | | What goes in it |
|---|---|---|
| `date`, `type` | required | `type`: `BUY`, `SELL`, `SWITCH_IN`, `SWITCH_OUT`, `DIVIDEND_REINVEST` (all with units, price, amount) · `DIVIDEND` (amount paid out) · `FEE` (amount: stamp duty, STT) · `PRICE` (price: a NAV) |
| `isin` | required | Identifies the scheme |
| `amfi_code` | | AMFI scheme code; with it, NAVs are fetched automatically |
| `scheme`, `name` | required | Full scheme name, and the short name shown on the dashboard |
| `amc`, `plan` | required | Fund house; `Direct` or `Regular` |
| `asset_class`, `category` | required | `equity`, `debt`, `gold` or `other`; a label like `Large cap index` |
| `balance_units` | | The statement's unit balance after this row; checked if filled |

```csv
date,type,isin,amfi_code,scheme,name,amc,plan,asset_class,category,units,price,amount,balance_units,note
2024-06-03,BUY,INF000X01011,100001,Example Nifty 50 Index Fund - Direct Growth,Example Nifty 50 Index Fund,Example MF,Direct,equity,Large cap index,100,10,999.95,100,Purchase
2024-06-03,FEE,INF000X01011,100001,Example Nifty 50 Index Fund - Direct Growth,Example Nifty 50 Index Fund,Example MF,Direct,equity,Large cap index,,,0.05,,Stamp duty
```

Switches between your own schemes (including "lateral shifts") are `SWITCH_OUT`/`SWITCH_IN`, so they
don't count as money in or out.

### Stocks & ETFs: `standard/stocks/`

`date,time,type,isin,symbol,exchange,series,units,price,amount,ratio,trade_id,order_id,note`

| Column | | What goes in it |
|---|---|---|
| `date`, `type` | required | `type`: `BUY`, `SELL` (units, price; amount defaults to units × price) · `DIVIDEND`, `FEE` (amount) · `BONUS` (units received) · `SPLIT` (ratio: new shares per old) · `PRICE` (price) |
| `symbol`, `exchange` | required | e.g. `INFY`, `NSE` or `BSE` |
| `isin` | | Matches a company across its NSE and BSE symbols; recommended |
| `time` | | Execution time (`HH:MM:SS`): same-day trades replay in this order |
| `series`, `trade_id`, `order_id` | | From the broker, for reference |

```csv
date,time,type,isin,symbol,exchange,series,units,price,amount,ratio,trade_id,order_id,note
2024-03-01,10:15:02,BUY,INE009A01021,INFY,NSE,EQ,10,1650,,,1001,2001,
```

Prices come from Yahoo Finance automatically. Splits and bonuses you don't record are worked out
from the price history. Once you've sold a holding, its prices aren't fetched any more: its charts
keep the history already downloaded, and a delisted share needs none.

### NPS: `standard/nps/`

`date,type,tier,scheme,scheme_title,fund_manager,scheme_class,plan,asset_class,category,share,units,price,amount,note`

| Column | | What goes in it |
|---|---|---|
| `date`, `type` | required | `type`: `BUY` (a contribution) · `SELL` · `SWITCH_IN`, `SWITCH_OUT` (fund-manager or allocation changes, mergers, dormancy moves) · `FEE` (charges, taken as units) · all with units, price (NAV), amount · `PRICE` (price) · `BALANCE` (units held; checked) |
| `tier` | required | `I` or `II` |
| `scheme` | required | The holding's name, e.g. `Alpha Scheme E · Tier I Direct` |
| `scheme_title`, `fund_manager`, `plan` | | As on the statement, e.g. `ALPHA PENSION FUND SCHEME E - TIER I DIRECT`, `Alpha`, `Direct` |
| `scheme_class` | | `E`, `C`, `G` or `A` for the classic schemes |
| `asset_class`, `category` | required | `equity`, `debt` or `other`; e.g. `Government bonds` |
| `share` | for BUY | `employee` or `employer`: your own contributions are 80CCD(1), your employer's 80CCD(2) |

### EPF: `standard/epf/`

`date,type,account,wage_month,employee,employer,pension,epf_wages,eps_wages,note`

One row per passbook entry. `employee` and `employer` are the two EPF shares.

`pension` (EPS) isn't counted in any value, because it pays a pension rather than being money you
can withdraw. The EPF tab shows it in its own **Pension (EPS)** section:
- **Paid in:** what each employer paid into it, closed accounts included. This comes from
  `CONTRIBUTION` rows, plus a pension figure on an account's first opening balance.
- **Service:** the distinct `wage_month`s you were paid into it (`Apr-2023` form), counted across
  employers against the 10 years a monthly pension needs.

| `type` | Meaning |
|---|---|
| `OPENING_BALANCE` | Dated 1 April. On an account's first row, a non-zero balance counts as money you put in |
| `CONTRIBUTION` | A monthly contribution (with `wage_month`, `epf_wages`, `eps_wages`) |
| `TRANSFER_IN`, `TRANSFER_OUT` | Your balance moving between your own employers' accounts. Not a withdrawal: no gain is booked, and the cost moves to the new account |
| `WITHDRAWAL` | Paid out to you |
| `INTEREST` | Credited once a year |
| `CLOSING_BALANCE` | Checked against the entries |

`account` names the employer's account, for example `Example Ltd`.

NPS works the same way: a `SWITCH_OUT` and `SWITCH_IN` (changing scheme or fund manager) book no
gain. See "Switches that aren't sales" under [How the numbers work](#how-the-numbers-work).

### PPF: `standard/ppf/`

`date,type,account,amount,note`. `type` is `DEPOSIT`, `INTEREST`, `WITHDRAWAL` or `BALANCE` (the
balance on that date).

### Fixed deposits: `standard/fixed_deposits/`

`date,type,amount,interest,rate,maturity_date,note`

For FDs that pay their interest at maturity. Add one row when you open an FD, and one when it
pays out, each in its own year's file.

| `type` | Fill in |
|---|---|
| `DEPOSIT` | `amount` (principal), `rate` (`7.1` or `0.071`), `maturity_date`, and a `note` such as `HDFC 2-year`, which becomes its name |
| `MATURITY` | `amount` (principal returned), `interest` (interest received), and the same `maturity_date` as its `DEPOSIT` row, which tells the app which FD it closes. Use it for breaking an FD early too |

Until it pays out, an FD's value is worked out from its rate, compounded quarterly.

```csv
date,type,amount,interest,rate,maturity_date,note
2025-06-01,DEPOSIT,200000,,7.1,2027-06-01,HDFC 2-year
2027-06-01,MATURITY,200000,30500,,2027-06-01,
```

### Gold: `standard/gold/`

`date,type,purity,units,price_per_gram,total_weight,note`

| `type` | Fill in |
|---|---|
| `BUY`, `SELL` | `purity`, `total_weight` (grams), `price_per_gram`; `units` is the number of pieces (optional) |
| `PRICE` | Optional: `purity`, `price_per_gram`, to use your own rate for a day instead of IBJA's |

Each purity is its own holding, e.g. "Gold · 22K".

**The rate is fetched automatically.** It's IBJA's daily closing benchmark (India Bullion and
Jewellers Association, the rate Sovereign Gold Bonds use), per gram, for `24K` (999), `22K` (916),
`18K` (750) and `14K` (585), or write the fineness itself (`999`, `995`, `916`, `750`, `585`).
- It's the bullion rate, so it excludes GST and making charges. A jeweller's price, or a coin's
  purchase price, is usually higher.
- ibjarates.com only shows the last few months. The app keeps every day it has fetched, so history
  builds up from your first fetch; before that, the growth chart values gold at cost.

```csv
date,type,purity,units,price_per_gram,total_weight,note
2024-10-30,BUY,22K,2,7350,20,coins
```

### Jewellery: `standard/jewellery/<metal>/`

A folder per metal, each with one file per financial year:

| Folder | Header |
|---|---|
| `gold/`, `silver/`, `platinum/` | `date,type,item,purity,units,price,total_weight,note` |
| `other/` (watches, diamonds, pearls, anything else) | `date,type,item,units,price,note` |

| Column | What goes in it |
|---|---|
| `type` | `BUY`, `SELL` or `PRICE` |
| `item` | What the piece is, such as `Necklace` or `Watch`. Rows with the same item (and purity) are one holding. |
| `purity` | Gold: `24K`, `22K`, `18K`, `14K` or a fineness. Silver and platinum: a fineness such as `999`, `925` or `950`. Not in `other/`. |
| `units` | Number of pieces. Optional for the metals. In `other/`, what the piece is counted in (1 if empty). |
| `price` | Per gram for gold, silver and platinum; per piece in `other/`. For `BUY` and `SELL`, what you paid or got, including making charges and GST (for the metals, the bill's total ÷ weight). For `PRICE`, what it's worth today. |
| `total_weight` | Grams, for `BUY` and `SELL` of gold, silver and platinum. Not in `other/`. |

**Gold, silver and platinum are valued automatically** at IBJA's daily rate for that metal and
purity. IBJA quotes gold at each fineness, and silver and platinum at 999 only, so `925` silver or
`950` platinum is the 999 rate scaled by purity.
- The rate excludes making charges and GST. So the gain shows what the metal would fetch against what
  you paid, and a new piece usually starts below cost.
- IBJA shows only a few days of platinum, so platinum history builds up from your first fetch.

**Pieces in `other/` have no daily rate.** They're counted in pieces, not grams. Add a `PRICE` row
(the price of one piece) whenever you want to update one. Until the first `PRICE` row, a piece is
valued at cost.

`gold/FY2024-25.csv`
```csv
date,type,item,purity,units,price,total_weight,note
2024-11-01,BUY,Necklace,22K,1,8650,24.5,wedding set
```

`silver/FY2024-25.csv`
```csv
date,type,item,purity,units,price,total_weight,note
2025-02-14,BUY,Anklets,925,2,120,60,
```

`other/FY2025-26.csv`, then `other/FY2026-27.csv` for later prices
```csv
date,type,item,units,price,note
2025-06-01,BUY,Diamond studs,2,27000,pair
2025-08-15,BUY,Watch,1,250000,
```
```csv
date,type,item,units,price,note
2026-12-01,PRICE,Diamond studs,,25000,jeweller's buy-back quote
2026-12-01,PRICE,Watch,,210000,resale quote
```

### Cash: `standard/cash/`

`date,account,balance,note`: the balance of each bank or savings account. Add a row whenever you
want to update one. Cash counts towards your total and emergency reserve, but not towards
investment returns.

### Other assets: `standard/other/`

`date,type,name,asset_class,liquidity,amount,note`, for property, crypto and so on.
- `type`: `BUY`, `SELL`, `FEE`, `INCOME` or `VALUE` (worth on that date).
- `asset_class`: `equity`, `debt`, `cash`, `gold`, `real_estate` or `other`.
- `liquidity`: `liquid`, `market` or `locked`.

---

## Settings: `settings.toml`

Your choices that change the numbers live in `~/Documents/finance-data/settings.toml`, next to your
data and never in this repository. `python -m finance init` creates it when it's missing, and never
overwrites it. Edit it in any text editor, then reload the dashboard; no re-import is needed.

```toml
[tax]
# The first financial year you filed under the new tax regime, or "never" for the old regime throughout.
new_regime_from = "FY2023-24"
```

| Setting | What it changes | Default (no file) |
|---|---|---|
| `tax.new_regime_from` | Which years count as new-regime for **Tax saving**. From that year on, only your employer's NPS contribution counts (80CCD(2)). Before it, 80C and 80CCD(1) count too. Write a year like `"FY2023-24"`, or `"never"`. | `"FY2023-24"`, when the new regime became the default |

`python -m finance status` prints what it read (`Tax regime: new from FY 2023-24 (settings.toml)`).
If the file has a mistake, `status` and the dashboard name the file and the value to fix.

---

## Troubleshooting

| You see | What to do |
|---|---|
| `the header must be exactly …` | Copy the header line shown into the file's first row. |
| `files must be named by financial year, like FY2024-25.csv` | Rename the file; check the two years are consecutive. |
| `line 14: 2025-04-02 is outside FY2024-25` | Move that row to the next year's file. |
| `'date' is '02/04/2025'; dates must be YYYY-MM-DD` | Excel can change date formats when saving; format the column as text or `YYYY-MM-DD`. |
| `! … skipped …, only FY….csv files are read` | Move other files (PDFs, spreadsheets) out of `standard/`, e.g. into `statements/`. |
| A balance warning (`… but balance_units says …`) | A row is missing or mistyped near that date; compare with the statement. |
| Yellow "Files in standard/ changed" banner | Run `python -m finance import`, then reload. |
| `Address already in use` | Use another port: `python -m finance serve --port 5001`. |
| `No module named flask` | Run `source .venv/bin/activate` inside `~/Documents/finance-dashboard` first. |
| `settings.toml: new_regime_from is …` | Write a financial year in quotes, like `"FY2023-24"`, or `"never"`. |

---

## How the numbers work

- **Invested:** what you paid for what you hold now. Units are matched oldest-first (FIFO), as tax
  rules require, and charges count as cost.
- **Net money in:** money you put in minus money you took out, netted per day within each instrument
  type. A same-day sell-and-rebuy is not new money, and switches between your own holdings are
  ignored. Types aren't netted against each other, so the Overview's money in and out are the sum
  of the tabs'.
- **Cash on the Overview:** Invested, XIRR, Lifetime gain and Net money in leave cash out, and are
  marked * (explained at the bottom of the page). Total value includes it.
- **XIRR:** the annualised return on your actual cash flows. Cash is left out.
- **Nifty 50 / FD comparison:** replays your exact deposits and withdrawals, on the same dates, into
  the UTI Nifty 50 Index Fund or a 7% FD.
- **Tax:** the rules for sales from 23 Jul 2024; the constants are in `finance/tax.py`.
  - Equity: 12.5% LTCG above ₹1.25L a year when held over 12 months, otherwise 20%.
  - Debt funds bought from April 2023, and FD interest: your slab rate.
  - Gold, jewellery and property: long-term after 24 months; gold ETFs and SGBs after 12 months.
  - EPF, PPF and NPS Tier I: tax-exempt.
- **Tax saving:** contributions that qualify for a deduction, before the yearly limits.
  - Old regime: ELSS, your EPF share and PPF (80C), your own NPS (80CCD(1)), your employer's NPS (80CCD(2)).
  - New regime: only your employer's NPS contribution (80CCD(2)).
  - Which years are new-regime comes from `new_regime_from` in [settings.toml](#settings-settingstoml).
- **Switches that aren't sales:** changing NPS scheme or fund manager, and moving EPF (or PPF)
  between employers or banks, isn't a sale and isn't taxed. So:
  - The switch books no gain, and the cost of what moved goes with it into the receiving scheme or
    account. The gain stays on paper there.
  - Its two sides are matched by date: a transfer in recorded before its transfer out (common for
    EPF) waits for it, and one switch out can feed several schemes.
  - In **Closed holdings** such a row reads "Moved, not sold".
  - A mutual fund switch, by contrast, is a sale in tax law and books its gain.

These are estimates to guide decisions, not tax advice.

## Privacy

- Your data lives only in `~/Documents/finance-data/`. The app refuses to use a data folder inside
  this repository.
- A test fails if a PDF, CSV, spreadsheet or JSON file ever appears in the repository, and
  `.gitignore` blocks them too.
- The standard files hold transactions only: no PAN, name, date of birth, UAN, PRAN, folio numbers or
  member IDs.
- The dashboard only accepts connections from your own computer (`127.0.0.1`).
- With people around, click the eye button at the top. Every amount on every tab turns into ₹•••,
  including units, prices, chart axes and tooltips; percentages and arrows stay visible. Your browser
  remembers the choice until you click it again.
- The download button's JSON file holds your whole portfolio, even with the eye button on. It leaves
  out local file paths, which would name your user account. Whatever you upload it to sees all of it.
- To fetch prices, the app sends fund codes to mfapi.in and stock symbols to Yahoo Finance, and reads
  the public ibjarates.com page for gold, silver and platinum, sending nothing about you. The page loads its chart library
  from cdnjs.cloudflare.com.

## For developers

```bash
pip install -r requirements-dev.txt
python -m pytest        # made-up data, no network; tests/test_data_folder.py is skipped unless asked
```

[CLAUDE.md](CLAUDE.md) explains the code structure and how to add an instrument.
[CONTRIBUTING.md](CONTRIBUTING.md) covers issues and pull requests, including never sharing real
financial data.
