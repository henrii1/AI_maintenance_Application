"""Optional importer for a customer's own licensed OREDA data.

OREDA is proprietary (OREDA members, DNV Veracity subscriptions, or the purchased handbook).
Onesi never bundles OREDA data. A customer who holds a licence can load their copy, transcribed
or exported into the CSV templates in resources/templates/. Every imported row carries the
licence it came under and the tenant that owns it, and is only usable while that licence allows.

Two templates:
- rates:      one row per class / subclass / observed failure / severity (failure rates, repair times)
- item_share: optional, how failures split across maintainable items and mechanisms
"""
from __future__ import annotations

import csv
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from backend.reliability.codes import EQUIPMENT_CLASSES, MECHANISMS, OBSERVED_FAILURES, SEVERITIES

SOURCE = "oreda"
ACCESS_TYPES = ("member", "associate", "subscription", "handbook")

RATE_COLUMNS = (
    "class_code", "subclass", "application", "observed_failure_code", "severity", "n_failures",
    "calendar_hours", "operational_hours", "rate_lower", "rate_mean", "rate_upper",
    "active_repair_hours_mean", "manhours_mean", "manhours_max", "source_ref",
)
REQUIRED_RATE_COLUMNS = ("class_code", "observed_failure_code", "severity", "rate_mean", "source_ref")
SHARE_COLUMNS = ("class_code", "subclass", "observed_failure_code", "maintainable_item",
                 "mechanism_code", "share_percent", "source_ref")
REQUIRED_SHARE_COLUMNS = ("class_code", "maintainable_item", "share_percent", "source_ref")


class ImportRefused(Exception):
    """The whole import is refused (no usable licence, wrong file shape)."""


@dataclass(frozen=True)
class OredaLicence:
    tenant_id: str
    holder: str             # the licensed company, as named on the licence
    access_type: str        # member | associate | subscription | handbook
    edition: str            # e.g. "Handbook 6th ed. 2015" or "OREDA@Cloud export 2026-11"
    licence_ref: str        # contract / order / membership reference
    valid_until: date | None = None   # None for a bought handbook; set for memberships and subscriptions

    def problems(self) -> list[str]:
        out = []
        for name in ("tenant_id", "holder", "edition", "licence_ref"):
            if not getattr(self, name).strip():
                out.append(f"licence {name} is empty")
        if self.access_type not in ACCESS_TYPES:
            out.append(f"licence access_type must be one of {', '.join(ACCESS_TYPES)}")
        if self.access_type != "handbook" and self.valid_until is None:
            out.append("membership and subscription licences need valid_until")
        return out

    def usable_on(self, day: date) -> bool:
        # OREDA's terms: extracted data may be used while access lasts (FAQ, oreda.com).
        # We do not try to apply the 10-years-after rule automatically; that stays a manual decision.
        return not self.problems() and (self.valid_until is None or day <= self.valid_until)


@dataclass(frozen=True)
class Provenance:
    source: str
    tenant_id: str
    licence_ref: str
    edition: str
    source_ref: str          # table / page / export row the value came from


@dataclass(frozen=True)
class RatePrior:
    class_code: str
    subclass: str
    application: str
    observed_failure_code: str
    severity: str
    rate_mean: float         # failures per 1e6 hours
    rate_lower: float | None
    rate_upper: float | None
    n_failures: int | None
    exposure_hours: float | None   # operational hours if given, else calendar hours
    active_repair_hours_mean: float | None
    manhours_mean: float | None
    manhours_max: float | None
    provenance: Provenance


@dataclass(frozen=True)
class ItemShare:
    class_code: str
    subclass: str
    observed_failure_code: str
    maintainable_item: str
    mechanism_code: str
    share: float             # 0..1
    provenance: Provenance


@dataclass
class ImportResult:
    rates: list[RatePrior] = field(default_factory=list)
    shares: list[ItemShare] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)   # "file:line: message"; rows with errors are skipped

    @property
    def ok(self) -> bool:
        return not self.errors


def _num(raw: str, name: str, errs: list[str], *, required: bool = False) -> float | None:
    raw = (raw or "").strip().replace(",", "")
    if not raw:
        if required:
            errs.append(f"{name} is required")
        return None
    try:
        v = float(raw)
    except ValueError:
        errs.append(f"{name} is not a number: {raw!r}")
        return None
    if v < 0:
        errs.append(f"{name} is negative")
    return v


def _read(path: Path, columns: Iterable[str], required: Iterable[str]) -> list[tuple[int, dict[str, str]]]:
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = [h.strip() for h in (reader.fieldnames or [])]
        missing = [c for c in required if c not in header]
        if missing:
            raise ImportRefused(f"{path.name}: missing columns {', '.join(missing)}")
        unknown = [h for h in header if h not in columns]
        if unknown:
            raise ImportRefused(f"{path.name}: unknown columns {', '.join(unknown)}")
        return [(i, {k.strip(): (v or "").strip() for k, v in row.items() if k}) for i, row in enumerate(reader, 2)]


def _check_class_and_failure(row: dict[str, str], errs: list[str], *, failure_required: bool) -> None:
    if row.get("class_code", "").upper() not in EQUIPMENT_CLASSES:
        errs.append(f"unknown class_code {row.get('class_code')!r}")
    fm = row.get("observed_failure_code", "").upper()
    if (fm or failure_required) and fm not in OBSERVED_FAILURES:
        errs.append(f"unknown observed_failure_code {row.get('observed_failure_code')!r}")


def import_oreda(licence: OredaLicence, rates_csv: Path, shares_csv: Path | None = None,
                 *, today: date | None = None) -> ImportResult:
    problems = licence.problems()
    if problems:
        raise ImportRefused("; ".join(problems))
    if not licence.usable_on(today or date.today()):
        raise ImportRefused(f"licence {licence.licence_ref} expired on {licence.valid_until}")

    def prov(ref: str) -> Provenance:
        return Provenance(SOURCE, licence.tenant_id, licence.licence_ref, licence.edition, ref)

    res = ImportResult()
    seen: set[tuple[str, str, str, str, str]] = set()
    for line, row in _read(rates_csv, RATE_COLUMNS, REQUIRED_RATE_COLUMNS):
        errs: list[str] = []
        _check_class_and_failure(row, errs, failure_required=True)
        sev = row.get("severity", "").lower()
        if sev not in SEVERITIES:
            errs.append(f"severity must be one of {', '.join(SEVERITIES)}")
        if not row.get("source_ref"):
            errs.append("source_ref is required (table and page, or export id)")
        mean = _num(row.get("rate_mean", ""), "rate_mean", errs, required=True)
        lo = _num(row.get("rate_lower", ""), "rate_lower", errs)
        hi = _num(row.get("rate_upper", ""), "rate_upper", errs)
        if mean is not None and ((lo is not None and lo > mean) or (hi is not None and hi < mean)):
            errs.append("rate_lower <= rate_mean <= rate_upper does not hold")
        nf = _num(row.get("n_failures", ""), "n_failures", errs)
        op = _num(row.get("operational_hours", ""), "operational_hours", errs)
        cal = _num(row.get("calendar_hours", ""), "calendar_hours", errs)
        rep = _num(row.get("active_repair_hours_mean", ""), "active_repair_hours_mean", errs)
        mh = _num(row.get("manhours_mean", ""), "manhours_mean", errs)
        mhx = _num(row.get("manhours_max", ""), "manhours_max", errs)
        key = (row.get("class_code", "").upper(), row.get("subclass", "").lower(),
               row.get("application", "").lower(), row.get("observed_failure_code", "").upper(), sev)
        if key in seen:
            errs.append("duplicate row for this class, subclass, application, failure and severity")
        if errs:
            res.errors += [f"{rates_csv.name}:{line}: {e}" for e in errs]
            continue
        seen.add(key)
        res.rates.append(RatePrior(
            class_code=key[0], subclass=row.get("subclass", ""), application=row.get("application", ""),
            observed_failure_code=key[3], severity=sev, rate_mean=mean, rate_lower=lo, rate_upper=hi,
            n_failures=int(nf) if nf is not None else None, exposure_hours=op if op is not None else cal,
            active_repair_hours_mean=rep, manhours_mean=mh, manhours_max=mhx, provenance=prov(row["source_ref"])))

    if shares_csv is not None:
        totals: dict[tuple[str, str, str], float] = {}
        for line, row in _read(shares_csv, SHARE_COLUMNS, REQUIRED_SHARE_COLUMNS):
            errs = []
            _check_class_and_failure(row, errs, failure_required=False)
            mech = row.get("mechanism_code", "")
            if mech and mech not in MECHANISMS:
                errs.append(f"unknown mechanism_code {mech!r}")
            if not row.get("maintainable_item"):
                errs.append("maintainable_item is required")
            pct = _num(row.get("share_percent", ""), "share_percent", errs, required=True)
            if pct is not None and pct > 100:
                errs.append("share_percent is over 100")
            if errs:
                res.errors += [f"{shares_csv.name}:{line}: {e}" for e in errs]
                continue
            group = (row["class_code"].upper(), row.get("subclass", "").lower(),
                     row.get("observed_failure_code", "").upper())
            totals[group] = totals.get(group, 0.0) + pct
            res.shares.append(ItemShare(group[0], row.get("subclass", ""), group[2], row["maintainable_item"],
                                        mech, pct / 100.0, prov(row["source_ref"])))
        for group, total in totals.items():
            if total > 100.5:
                res.errors.append(f"{shares_csv.name}: shares for {'/'.join(g for g in group if g)} add up to "
                                  f"{total:.1f}%, over 100%")
    return res
