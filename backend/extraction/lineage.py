"""Lineage: where every extracted record came from and how it was coded."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Lineage:
    tenant_id: str
    source_system: str        # e.g. "sap-s4", "sap-ecc", "maximo", "csv"
    entity: str               # endpoint, object structure, table or file the record came from
    source_key: str           # the record's key in that system (notification no., WO no., row no.)
    extracted_at: str         # ISO timestamp of the extraction run
    run_id: str               # extraction run, so a whole run can be re-mapped or rolled back
    mapping_version: str      # version of the approved mapping spec that produced this row


@dataclass(frozen=True)
class FieldCoding:
    """How one coded field on a record got its value."""
    value: str | None
    method: str               # "rule" (approved code map) | "llm" (free text) | "human" | "none"
    confidence: float         # 0..1
    detail: str = ""          # code map entry id, or model + prompt version, or reviewer
