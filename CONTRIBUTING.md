# Contributing

Thanks for taking a look. This is a personal project with one maintainer, so please read this
before opening an issue or a pull request.

## Never share real financial data

That means no statements, CSVs, ledgers, or screenshots with real amounts, names, PAN, folio, UAN or
PRAN numbers. This applies to issues, pull requests, tests and commit messages alike.

If a file won't import, describe the problem with a few **made-up rows** in the standard format,
and include the error message `python -m finance import` printed. The tests work the same way:
`tests/test_privacy.py` fails if a data file appears in the repository.

## What fits

- **The app reads only its standard CSV format**, one file per instrument per financial year (see
  [Standard formats](README.md#standard-formats)). Please don't add parsers for CAS PDFs, broker
  exports or other raw statements: convert those outside the repository.
- **It runs locally only**, on `127.0.0.1`. Changes that expose it to a network won't be merged.
- Bug fixes are welcome. For a new feature, open an issue first so we can agree it fits before you
  build it.

## Making a change

```bash
python3 -m venv .venv && source .venv/bin/activate && pip install -r requirements-dev.txt
python -m pytest        # made-up data, no network
```

- [CLAUDE.md](CLAUDE.md) explains the code structure and conventions, and how to add an instrument
  or a column.
- To try a UI change, use a throwaway data folder of made-up rows: see
  [Checking UI changes without personal data](CLAUDE.md#checking-ui-changes-without-personal-data).
- Add tests for what you change, and keep the suite passing.

## Reviews

Every pull request to `main` needs the maintainer's review, and the maintainer decides what gets
merged. It may take a while, and a change that doesn't fit this personal setup may be declined
even if it works.

Found a security problem? Please don't open a public issue. Contact the maintainer through their
GitHub profile instead.
