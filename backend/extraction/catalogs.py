"""Where the coded parts of SAP PM and Maximo land in the Onesi schema.

SAP PM notifications carry catalog codes, each as code group + code:
  object part (catalog type B), damage (C), cause (5), activity (A), task (2), coding (D).
Maximo work orders carry a failure report along one failure hierarchy:
  failure class -> problem -> cause -> remedy (tables FAILURECODE, FAILURELIST, FAILUREREPORT).
Each customer customises these, so these are only the default targets the agent starts from.
"""
from __future__ import annotations

# source dimension -> Onesi target field(s), in order of how often it fits
SAP_CATALOG_TARGETS: dict[str, tuple[str, ...]] = {
    "B": ("maintainable_item",),
    # SAP damage codes often mix what was seen (leak) with how it failed (worn): try both
    "C": ("observed_failure", "mechanism"),
    "5": ("cause",),
    "A": ("maintenance_activity",),
    "2": ("maintenance_activity",),
    "D": ("observed_failure",),
}

MAXIMO_HIERARCHY_TARGETS: dict[str, tuple[str, ...]] = {
    "failure_class": ("equipment_class",),
    "problem": ("observed_failure",),
    "cause": ("mechanism", "cause"),
    "remedy": ("maintenance_activity",),
}

TARGET_FIELDS = ("equipment_class", "maintainable_item", "observed_failure", "mechanism", "cause",
                 "maintenance_activity")
