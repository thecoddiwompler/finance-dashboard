"""The ledger: normalised holdings written by importers and read by the dashboard.

One JSON file per importer in <data folder>/ledger/, recording which standard files it was built from
so the dashboard can tell you when they changed since the last import.
"""

import json
import os
from dataclasses import dataclass
from datetime import datetime, timezone

from .importers import IMPORTERS
from .instruments import carry_switch_costs, from_record
from .models import Record


def fingerprint(paths, folder):
    return [{"file": str(p.relative_to(folder)), "size": p.stat().st_size, "mtime": int(p.stat().st_mtime)}
            for p in paths]


def write(data_paths, importer, result, files):
    """Save an import. With no files left, the ledger entry is removed."""
    out = data_paths.ledger / f"{importer.key}.json"
    if not files:
        out.unlink(missing_ok=True)
        return None
    document = {
        "importer": importer.key,
        "title": importer.title,
        "imported_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "period": [d.isoformat() for d in result.period] if result.period else None,
        "sources": fingerprint(files, data_paths.standard / importer.key),
        "instruments": [r.to_dict() for r in result.records],
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(document, indent=1, ensure_ascii=False))
    os.replace(tmp, out)  # never leave a half-written ledger behind
    return out


@dataclass
class Book:
    instruments: list
    sources: list   # one entry per non-empty ledger file
    stale: list     # importer titles whose files changed since the last import


def stale(data_paths):
    changed = []
    for importer in IMPORTERS:
        files = importer.find(data_paths.standard)
        path = data_paths.ledger / f"{importer.key}.json"
        recorded = json.loads(path.read_text())["sources"] if path.exists() else []
        if fingerprint(files, data_paths.standard / importer.key) != recorded:
            changed.append(importer.title)
    return changed


def load(data_paths):
    instruments, sources = [], []
    for path in sorted(data_paths.ledger.glob("*.json")):
        document = json.loads(path.read_text())
        records = [Record.from_dict(r) for r in document["instruments"]]
        if not records:
            continue
        instruments += [from_record(r) for r in records]
        sources.append({"key": document["importer"], "title": document["title"], "count": len(records),
                        "imported_at": document["imported_at"],
                        "period": document.get("period"), "files": [s["file"] for s in document["sources"]]})
    carry_switch_costs(instruments)
    return Book(instruments, sources, stale(data_paths))
