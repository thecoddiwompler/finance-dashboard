"""Command line: python -m finance {init, import, status, serve}."""

import argparse
import sys
import threading
from datetime import date

from . import ledger, report, tax
from .config import (DATA_DIR_ENV, DEFAULT_DATA_DIR, SETTINGS_TEMPLATE, DataDirError, SettingsError, data_paths,
                     load_settings)
from .importers import BY_KEY, IMPORTERS, StatementError

DATA_README = """\
Personal finance data, read by the finance-dashboard app. Keep this folder private and out of git.

standard/     THE ONLY FILES THE APP READS. One folder per instrument, one CSV per financial year:
                standard/<instrument>/FY2024-25.csv
              Jewellery has a folder per metal: standard/jewellery/gold/FY2024-25.csv.
              Each instrument has a fixed header (README.md in the finance-dashboard repository).
              Dates are YYYY-MM-DD and every row must belong to its file's financial year.
              After changing anything here, run `python -m finance import`.
statements/   Your original downloads (CAS PDFs, passbooks, broker exports), kept for reference.
              The app never reads them; convert new ones into standard/ first.
settings.toml Your settings, such as the first year you filed under the new tax regime. Edit freely.
last-transactions.md
              The latest entry per instrument, so you know where new rows start. Rewritten by
              `python -m finance import` and each time the dashboard starts.
ledger/       Written by `python -m finance import`. Don't edit; re-import instead.
cache/        Downloaded price history. Safe to delete.
"""


def cmd_init(paths, _args):
    for folder in (paths.standard, paths.ledger, paths.prices):
        folder.mkdir(parents=True, exist_ok=True)
    this_year = tax.fy_label(tax.fy_start(date.today())).replace("FY ", "FY")
    for importer in IMPORTERS:
        for part in importer.layout():
            folder = paths.standard / importer.key / part
            folder.mkdir(parents=True, exist_ok=True)
            if not any(folder.glob("FY*.csv")):  # an empty file with the right header, to fill in
                (folder / f"{this_year}.csv").write_text(importer.template(part))
    if not paths.settings.exists():  # never overwrite your choices
        paths.settings.write_text(SETTINGS_TEMPLATE)
    (paths.root / "README.txt").write_text(DATA_README)
    print(f"Data folder ready: {paths.root}")
    print("Fill in its standard/ folders, then run: python -m finance import")
    return 0


def cmd_import(paths, args):
    if not paths.standard.is_dir():
        print(f"No standard folder at {paths.standard}. Run `python -m finance init` first.")
        return 1
    unknown = [k for k in args.only if k not in BY_KEY]
    if unknown:
        print(f"Unknown instrument(s): {', '.join(unknown)}. Choose from: {', '.join(BY_KEY)}")
        return 2
    failed = False
    for importer in [BY_KEY[k] for k in args.only] if args.only else IMPORTERS:
        files = importer.find(paths.standard)
        for skipped in importer.ignored(paths.standard):
            print(f"! {importer.title}: skipped {skipped.relative_to(paths.standard)}, only FY….csv files are read")
        if not files and not (paths.ledger / f"{importer.key}.json").exists():
            continue
        try:
            result = importer.read(files)
        except StatementError as exc:
            print(f"✗ {importer.title}: {exc}")
            failed = True
            continue
        ledger.write(paths, importer, result, files)
        if not result.records:
            print(f"· {importer.title}: no entries yet")
            continue
        txns = sum(len(r.transactions) for r in result.records)
        print(f"✓ {importer.title}: {len(result.records)} holding(s), {txns} transaction(s) from {len(files)} file(s)")
        for warning in result.warnings:
            print(f"    ! {warning}")
    print(f"Last transactions: {report.write_last_transactions(paths)}")
    return 1 if failed else 0


def cmd_status(paths, _args):
    print(f"Data folder: {paths.root}")
    try:
        settings = load_settings(paths)
        since = tax.fy_label(settings.new_regime_from) if settings.new_regime_from is not None else "never"
        source = paths.settings.name if paths.settings.exists() else "default; run init to create settings.toml"
        print(f"Tax regime:  new from {since} ({source})\n")
    except SettingsError as exc:
        print(f"Tax regime:  ✗ {exc}\n")
    book = ledger.load(paths)
    counts = {source["key"]: source["count"] for source in book.sources}
    for importer in IMPORTERS:
        files, skipped = importer.find(paths.standard), importer.ignored(paths.standard)
        folder = f"standard/{importer.key}/"
        print(f"  {importer.title:<15} {folder:<26} {len(files)} file(s), {counts.get(importer.key, 0)} holding(s) imported")
        for path in files + skipped:
            note = "" if path in files else "  (skipped: not an FY….csv file in its place)"
            print(f"      {path.relative_to(paths.standard / importer.key)}{note}")
    if book.stale:
        print(f"\nChanged since the last import: {', '.join(book.stale)}. Run `python -m finance import`.")
    else:
        print("\nEverything is imported.")
    return 0


def cmd_serve(paths, args):
    from .web import create_app

    app = create_app(paths)
    threading.Thread(target=app.refresh_prices, daemon=True).start()
    print(f"Last transactions: {report.write_last_transactions(paths)}")
    print(f"Dashboard: http://127.0.0.1:{args.port}  (data: {paths.root})")
    app.run(host="127.0.0.1", port=args.port)  # local only: never exposed to the network
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m finance", description="Personal finance dashboard")
    parser.add_argument("--data-dir", help=f"data folder (default: ${DATA_DIR_ENV} or {DEFAULT_DATA_DIR})")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="create the data folder, with a standard/ folder and empty CSV per instrument")
    importing = sub.add_parser("import", help="read standard/ and rebuild the ledger")
    importing.add_argument("only", nargs="*", metavar="instrument", help=f"limit to some of: {', '.join(BY_KEY)}")
    sub.add_parser("status", help="show what's imported and whether files changed since")
    serving = sub.add_parser("serve", help="run the dashboard on http://127.0.0.1")
    serving.add_argument("--port", type=int, default=5000)
    args = parser.parse_args(argv)

    try:
        paths = data_paths(args.data_dir)
    except DataDirError as exc:
        print(exc, file=sys.stderr)
        return 2
    commands = {"init": cmd_init, "import": cmd_import, "status": cmd_status, "serve": cmd_serve}
    return commands[args.command](paths, args)


if __name__ == "__main__":
    sys.exit(main())
