"""Connectors the extraction agent can use. All are read-only.

Each connector exposes the same four calls, which become the agent's tools:
list_entities, describe(entity), sample(entity, n), fetch(entity, since=None).
API connectors (SAP OData or RFC, Maximo REST) implement the same protocol over ReadOnlyHttp.
CsvConnector is the fallback when a customer can only give exports.
"""
from __future__ import annotations

import csv
from collections.abc import Iterator
from pathlib import Path
from typing import Protocol


class Connector(Protocol):
    system: str

    def list_entities(self) -> list[str]: ...

    def describe(self, entity: str) -> list[str]: ...

    def sample(self, entity: str, n: int = 200) -> list[dict[str, str]]: ...

    def fetch(self, entity: str, since: str | None = None) -> Iterator[tuple[str, dict[str, str]]]: ...


class CsvConnector:
    """A folder of CSV exports; each file is one entity. Keys are file:line."""
    system = "csv"

    def __init__(self, folder: Path, changed_field: str | None = None):
        self.folder = folder
        self.changed_field = changed_field   # column holding a last-changed timestamp, if any

    def _path(self, entity: str) -> Path:
        p = (self.folder / f"{entity}.csv").resolve()
        if p.parent != self.folder.resolve() or not p.is_file():
            raise KeyError(f"no entity {entity!r}")
        return p

    def list_entities(self) -> list[str]:
        return sorted(p.stem for p in self.folder.glob("*.csv"))

    def describe(self, entity: str) -> list[str]:
        with self._path(entity).open(newline="", encoding="utf-8-sig") as f:
            return [h.strip() for h in next(csv.reader(f), [])]

    def fetch(self, entity: str, since: str | None = None) -> Iterator[tuple[str, dict[str, str]]]:
        with self._path(entity).open(newline="", encoding="utf-8-sig") as f:
            for line, row in enumerate(csv.DictReader(f), 2):
                rec = {(k or "").strip(): (v or "").strip() for k, v in row.items()}
                if since and self.changed_field and rec.get(self.changed_field, "") <= since:
                    continue
                yield f"{entity}.csv:{line}", rec

    def sample(self, entity: str, n: int = 200) -> list[dict[str, str]]:
        out = []
        for _, rec in self.fetch(entity):
            out.append(rec)
            if len(out) >= n:
                break
        return out
