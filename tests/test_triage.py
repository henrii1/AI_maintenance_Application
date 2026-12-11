"""Triage: rules decide what they can, the agent decides the rest, guard rules hold either way."""
import pytest

from backend.extraction.triage import Fingerprint, SectionRoute, TriageDecision, triage


def never_called(fp):
    raise AssertionError("agent should not be called")


def test_known_shapes_skip_the_agent():
    tpl = Fingerprint("s1", "acme", "table", "stock_list", is_onesi_template=True)
    assert triage(tpl, never_called).path == "deterministic"
    mapped = Fingerprint("s2", "acme", "api_entity", "MaintenanceNotification", columns=("a",), known_spec="map-v3")
    d = triage(mapped, never_called)
    assert (d.path, d.decided_by) == ("deterministic", "rule")


def test_data_book_pdf_is_routed_section_by_section():
    fp = Fingerprint("s3", "acme", "pdf", "P-101 vendor data book", pages=420,
                     section_titles=("Datasheet", "Spare parts list", "Troubleshooting", "Overhaul procedure"))

    def agent(f):
        return TriageDecision(f.source_id, "agentic", ("specs", "parts", "failure_knowledge", "task_templates"),
                              "mixed vendor data book", "agent", (
                                  SectionRoute("Datasheet", ("specs",), "agentic"),
                                  SectionRoute("Spare parts list", ("parts",), "deterministic"),
                                  SectionRoute("Troubleshooting", ("failure_knowledge",), "agentic"),
                                  SectionRoute("Overhaul procedure", ("task_templates",), "agentic")))
    d = triage(fp, agent)
    assert d.path == "agentic" and len(d.sections) == 4 and not d.needs_ocr
    assert d.sections[1].path == "deterministic"


def test_guard_rules_override_the_agent():
    scanned = Fingerprint("s4", "acme", "pdf", "old manual", pages=80, text_layer_share=0.1)
    d = triage(scanned, lambda f: TriageDecision(f.source_id, "deterministic", ("specs",), "looks simple", "agent"))
    assert d.path == "agentic" and d.needs_ocr and d.decided_by == "agent+rule"

    wo = Fingerprint("s5", "acme", "table", "wo_export", columns=("wo", "text"), known_spec="map-v1",
                     free_text_columns=("text",))
    d = triage(wo, lambda f: TriageDecision(f.source_id, "deterministic", ("event_history",), "mapped", "agent"))
    assert d.path == "deterministic" and "free-text coding" in d.reason

    mixed = Fingerprint("s6", "acme", "pdf", "sop pack", pages=30)
    d = triage(mixed, lambda f: TriageDecision(f.source_id, "deterministic", ("company_practices",), "x", "agent",
                                               (SectionRoute("Permit rules", ("company_practices",), "agentic"),)))
    assert d.path == "agentic"


def test_agent_answers_are_validated():
    fp = Fingerprint("s7", "acme", "pdf", "x", pages=3)
    with pytest.raises(ValueError):
        triage(fp, lambda f: TriageDecision(f.source_id, "agentic", ("somewhere",), "x", "agent"))
    with pytest.raises(ValueError):
        triage(fp, lambda f: TriageDecision("other", "agentic", ("specs",), "x", "agent"))
    with pytest.raises(ValueError):
        triage(fp, lambda f: TriageDecision(f.source_id, "maybe", ("specs",), "x", "agent"))
