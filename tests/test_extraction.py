"""Agentic extraction building blocks: read-only access, CSV fallback, profiling, mapping, lineage."""
import pytest

from backend.extraction.connectors import CsvConnector
from backend.extraction.mapping import CodeMapProposal, MappingSpec, route
from backend.extraction.profile import is_catch_all, profile_codes
from backend.extraction.readonly import ReadOnlyHttp, WriteRefused


def test_readonly_http_refuses_writes_and_foreign_hosts():
    sent = []
    http = ReadOnlyHttp("acme", {"sap.acme.example"}, lambda m, u, **k: sent.append((m, u)) or "ok")
    assert http.get("https://sap.acme.example/odata/API_MAINTNOTIFICATION/$metadata") == "ok"
    for m in ("POST", "PUT", "PATCH", "DELETE", "MERGE"):
        with pytest.raises(WriteRefused):
            http.request(m, "https://sap.acme.example/odata/x")
    with pytest.raises(WriteRefused, match="not part of this tenant"):
        http.get("https://sap.other.example/odata/x")
    assert sent == [("GET", "https://sap.acme.example/odata/API_MAINTNOTIFICATION/$metadata")]


def test_csv_connector_lists_describes_and_fetches_since(tmp_path):
    (tmp_path / "notifications.csv").write_text(
        "qmnum,equnr,damage,text,changed\n1001,P-101,LEAK,seal dripping at drive end,2026-01-05\n"
        "1002,P-101,OTH,bearing housing hot and noisy,2026-03-01\n")
    c = CsvConnector(tmp_path, changed_field="changed")
    assert c.list_entities() == ["notifications"]
    assert c.describe("notifications")[:3] == ["qmnum", "equnr", "damage"]
    assert [k for k, _ in c.fetch("notifications", since="2026-02-01")] == ["notifications.csv:3"]
    assert len(c.sample("notifications", 1)) == 1
    with pytest.raises(KeyError):
        c.describe("../secrets")


def test_profile_flags_overloaded_catch_all_codes():
    recs = ([{"damage": "LEAK", "text": "seal dripping at the drive end"}] * 5
            + [{"damage": "OTH", "text": "bearing housing very hot after restart"}] * 3
            + [{"damage": "", "text": "x"}] * 2)
    p = profile_codes(recs, "damage", text_field="text")
    assert p.total == 10 and p.other_share == pytest.approx(0.3) and p.blank_share == pytest.approx(0.2)
    assert p.overloaded and p.text_share == pytest.approx(0.8)
    assert is_catch_all("ZZZ") and is_catch_all("X1", "Miscellaneous") and not is_catch_all("LEAK")


def prop(**kw):
    base = dict(id="p1", tenant_id="acme", source_system="sap-s4", dimension="C", source_code="PUMP/LEAK",
                source_label="Seal leaking", target_field="observed_failure", target_code="ELP",
                confidence=0.95, rationale="label and 40 sampled texts describe process leaks")
    base.update(kw)
    return CodeMapProposal(**base)


def test_routing_by_confidence_safety_and_catch_all():
    assert route(prop()).status == "accepted"
    assert route(prop(confidence=0.7)).status == "needs_review"
    assert route(prop(safety_related=True)).status == "needs_review"
    assert route(prop(confidence=0.2)).status == "rejected"
    assert route(prop(source_code="PUMP/OTH", source_label="Other")).status == "rejected"
    assert route(prop(target_code=None)).status == "rejected"
    with pytest.raises(ValueError):
        route(prop(target_field="colour"))


def test_mapping_spec_applies_only_approved_entries_with_lineage():
    spec = MappingSpec("acme", "sap-s4", "map-v3")
    spec.add(route(prop()))
    with pytest.raises(ValueError):
        spec.add(route(prop(id="p2", confidence=0.6)))          # still needs review
    with pytest.raises(ValueError):
        spec.add(route(prop(id="p3", tenant_id="other")))        # never across tenants
    target, coding = spec.code("C", "PUMP/LEAK")
    assert target == "observed_failure" and coding.value == "ELP"
    assert coding.method == "rule" and coding.detail == "map-v3:p1"
    target, coding = spec.code("C", "PUMP/OTH")
    assert target is None and coding.method == "none"
