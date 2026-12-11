"""Failure-rate priors: which source is used when, and how they combine.

Precedence, from most to least specific:
1. Site history for this tag, then for the same equipment model in this company's fleet
   (CMMS history and confirmed failures from closed Onesi jobs, both stored as failure events).
2. OREDA, only if this company imported it under a licence that is usable today.
3. The Onesi standard library default for the class.

Sources are combined, not swapped: the best available generic rate (OREDA, else the standard
library) is a gamma prior, and site failures over site operating hours update it
(gamma-Poisson). The prior's weight is capped so a large generic population cannot drown out
what this site has actually seen. Technician feedback only enters through confirmed failure
events; it never edits an OREDA row.

OREDA rows only ever supply rates, failure mode and item shares, and repair times. They never
supply specs, checks or repair steps.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from backend.reliability.oreda_import import OredaLicence, RatePrior

PER = 1e6                      # rates are per 1e6 hours
DEFAULT_PRIOR_FAILURES = 1.0   # weight given to a standard-library default (in equivalent failures)
MAX_PRIOR_FAILURES = 5.0       # cap on how many equivalent failures a generic prior may count for


@dataclass(frozen=True)
class SiteEvidence:
    """Failure events and operating hours. A fleet figure must exclude the tag passed alongside it."""
    scope: str                 # "tag" or "model_fleet"
    failures: int
    operating_hours: float


@dataclass(frozen=True)
class RateEstimate:
    rate: float                # failures per 1e6 hours
    prior_source: str          # "oreda" | "standard"
    sources: tuple[str, ...]   # every source that contributed, most specific first, for display


def _prior(oreda: RatePrior | None, licences: dict[str, OredaLicence], tenant_id: str,
           standard_rate: float, today: date) -> tuple[float, float, str, str]:
    """Returns (alpha, beta_hours, source, label)."""
    if oreda is not None:
        lic = licences.get(oreda.provenance.licence_ref)
        usable = (lic is not None and lic.tenant_id == tenant_id == oreda.provenance.tenant_id
                  and lic.usable_on(today))
        if usable and oreda.rate_mean > 0:
            n = oreda.n_failures or DEFAULT_PRIOR_FAILURES
            alpha = min(float(n), MAX_PRIOR_FAILURES)
            beta = alpha / (oreda.rate_mean / PER)
            return alpha, beta, "oreda", f"OREDA ({oreda.provenance.edition}, licence {lic.licence_ref})"
    alpha = DEFAULT_PRIOR_FAILURES
    return alpha, alpha / (standard_rate / PER), "standard", "Onesi standard library"


def estimate_rate(*, tenant_id: str, standard_rate: float, oreda: RatePrior | None = None,
                  licences: dict[str, OredaLicence] | None = None, tag: SiteEvidence | None = None,
                  fleet: SiteEvidence | None = None, today: date | None = None) -> RateEstimate:
    if standard_rate <= 0:
        raise ValueError("standard_rate must be positive")
    alpha, beta, prior_source, label = _prior(oreda, licences or {}, tenant_id, standard_rate,
                                              today or date.today())
    sources = [label]
    # Fleet first, then tag on top, so the tag's own history counts most.
    for ev, name in ((fleet, "company fleet history"), (tag, "this tag's history")):
        if ev is not None and ev.operating_hours > 0:
            alpha += ev.failures
            beta += ev.operating_hours
            sources.insert(0, f"{name} ({ev.failures} failures in {ev.operating_hours:,.0f} h)")
    return RateEstimate(rate=alpha / beta * PER, prior_source=prior_source, sources=tuple(sources))
