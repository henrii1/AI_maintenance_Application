"""OREDA importer and rate priors. All numbers here are made up for the tests, not OREDA data."""
from datetime import date

import pytest

from backend.reliability.oreda_import import ImportRefused, OredaLicence, import_oreda
from backend.reliability.priors import SiteEvidence, estimate_rate

HEADER = ("class_code,subclass,application,observed_failure_code,severity,n_failures,calendar_hours,"
          "operational_hours,rate_lower,rate_mean,rate_upper,active_repair_hours_mean,manhours_mean,"
          "manhours_max,source_ref\n")
LIC = OredaLicence(tenant_id="acme", holder="Acme Oil", access_type="subscription",
                   edition="OREDA@Cloud export 2026-11", licence_ref="VER-123", valid_until=date(2027, 6, 30))
TODAY = date(2026, 12, 11)


def write(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text)
    return p


def test_valid_rows_import_with_provenance(tmp_path):
    rates = write(tmp_path, "r.csv", HEADER +
                  "PU,centrifugal,oil process,ELP,critical,20,,4000000,2.5,5.0,8.0,10,30,90,Vol1 p.10\n"
                  "pu,centrifugal,oil process,VIB,degraded,8,,4000000,,2.0,,,,,Vol1 p.10\n")
    res = import_oreda(LIC, rates, today=TODAY)
    assert res.ok, res.errors
    assert [r.observed_failure_code for r in res.rates] == ["ELP", "VIB"]
    r = res.rates[0]
    assert r.class_code == "PU" and r.exposure_hours == 4_000_000 and r.n_failures == 20
    assert r.provenance.source == "oreda" and r.provenance.licence_ref == "VER-123"
    assert r.provenance.tenant_id == "acme" and r.provenance.source_ref == "Vol1 p.10"


def test_bad_rows_are_reported_and_skipped(tmp_path):
    rates = write(tmp_path, "r.csv", HEADER +
                  "XX,,,ELP,critical,,,,,5,,,,,ref\n"          # unknown class
                  "PU,,,ZZZ,critical,,,,,5,,,,,ref\n"          # unknown failure code
                  "PU,,,ELP,severe,,,,,5,,,,,ref\n"            # bad severity
                  "PU,,,ELP,critical,,,,6,5,8,,,,ref\n"        # lower > mean
                  "PU,,,ELP,critical,,,,,5,,,,,\n"             # no source_ref
                  "PU,,,ELP,critical,,,,,5,,,,,ref\n"          # good
                  "PU,,,ELP,critical,,,,,7,,,,,ref\n")         # duplicate of the good row
    res = import_oreda(LIC, rates, today=TODAY)
    assert len(res.rates) == 1
    assert len(res.errors) == 6
    assert res.errors[0].startswith("r.csv:2:")


def test_import_refused_without_usable_licence(tmp_path):
    rates = write(tmp_path, "r.csv", HEADER + "PU,,,ELP,critical,,,,,5,,,,,ref\n")
    with pytest.raises(ImportRefused, match="valid_until"):
        import_oreda(OredaLicence("acme", "Acme", "member", "ed", "M-1"), rates, today=TODAY)
    with pytest.raises(ImportRefused, match="expired"):
        import_oreda(LIC, rates, today=date(2027, 7, 1))
    with pytest.raises(ImportRefused, match="holder"):
        import_oreda(OredaLicence("acme", " ", "handbook", "6th ed. 2015", "PO-9"), rates, today=TODAY)


def test_unknown_columns_refused(tmp_path):
    rates = write(tmp_path, "r.csv", HEADER.strip() + ",extra\n")
    with pytest.raises(ImportRefused, match="unknown columns"):
        import_oreda(LIC, rates, today=TODAY)


def test_item_shares_checked_against_100_percent(tmp_path):
    rates = write(tmp_path, "r.csv", HEADER)
    shares = write(tmp_path, "s.csv", "class_code,subclass,observed_failure_code,maintainable_item,"
                   "mechanism_code,share_percent,source_ref\n"
                   "PU,centrifugal,ELP,Seals,2.4,70,t1\n"
                   "PU,centrifugal,ELP,Casing,9.9,10,t1\n"     # bad mechanism
                   "PU,centrifugal,ELP,Valves,,40,t1\n")
    res = import_oreda(LIC, rates, shares, today=TODAY)
    assert [s.maintainable_item for s in res.shares] == ["Seals", "Valves"]
    assert res.shares[0].share == pytest.approx(0.7)
    assert any("mechanism_code" in e for e in res.errors)
    assert any("110.0%" in e for e in res.errors)


def _oreda_row(tmp_path):
    rates = write(tmp_path, "r.csv", HEADER + "PU,centrifugal,,ELP,critical,50,,10000000,,5.0,,,,,ref\n")
    return import_oreda(LIC, rates, today=TODAY).rates[0]


def test_prior_falls_back_to_standard_library():
    est = estimate_rate(tenant_id="acme", standard_rate=10.0, today=TODAY)
    assert est.rate == pytest.approx(10.0)
    assert est.prior_source == "standard"


def test_oreda_prior_used_only_for_its_tenant_and_while_licensed(tmp_path):
    row = _oreda_row(tmp_path)
    lic = {LIC.licence_ref: LIC}
    assert estimate_rate(tenant_id="acme", standard_rate=10, oreda=row, licences=lic,
                         today=TODAY).prior_source == "oreda"
    assert estimate_rate(tenant_id="other", standard_rate=10, oreda=row, licences=lic,
                         today=TODAY).prior_source == "standard"
    assert estimate_rate(tenant_id="acme", standard_rate=10, oreda=row, licences=lic,
                         today=date(2028, 1, 1)).prior_source == "standard"


def test_site_history_updates_and_is_listed_first(tmp_path):
    row = _oreda_row(tmp_path)
    lic = {LIC.licence_ref: LIC}
    base = estimate_rate(tenant_id="acme", standard_rate=10, oreda=row, licences=lic, today=TODAY)
    assert base.rate == pytest.approx(5.0)
    # This tag failed 4 times in 100,000 h (40 per 1e6 h): the estimate moves well towards it,
    # because the 50-failure OREDA prior is capped at 5 equivalent failures.
    est = estimate_rate(tenant_id="acme", standard_rate=10, oreda=row, licences=lic, today=TODAY,
                        tag=SiteEvidence("tag", 4, 100_000))
    assert est.rate == pytest.approx((5 + 4) / (1_000_000 + 100_000) * 1e6)
    assert est.rate > 8
    assert est.sources[0].startswith("this tag's history")
    assert est.sources[-1].startswith("OREDA")
