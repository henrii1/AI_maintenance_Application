"""Onesi code lists that map to ISO 14224 (2016).

Onesi keeps its own codes with an ISO column; for the codes below ours equal ISO's.
Check these lists against a licensed copy of ISO 14224 before freezing them.
"""
from __future__ import annotations

# Equipment classes in scope (rotating equipment), keyed by ISO 14224 class code.
EQUIPMENT_CLASSES: dict[str, str] = {
    "CE": "Combustion engines",
    "CO": "Compressors",
    "EG": "Electric generators",
    "EM": "Electric motors",
    "FA": "Blowers and fans",
    "GT": "Gas turbines",
    "PU": "Pumps",
    "ST": "Steam turbines",
    "TE": "Turboexpanders",
}

# Observed failure ("failure mode" in ISO 14224) codes for rotating equipment.
OBSERVED_FAILURES: dict[str, str] = {
    "AIR": "Abnormal instrument reading",
    "BRD": "Breakdown",
    "ELF": "External leakage - fuel",
    "ELP": "External leakage - process medium",
    "ELU": "External leakage - utility medium",
    "ERO": "Erratic output",
    "FTS": "Fail to start on demand",
    "HIO": "High output",
    "INL": "Internal leakage",
    "LOO": "Low output",
    "NOI": "Noise",
    "OHE": "Overheating",
    "OTH": "Other",
    "PDE": "Parameter deviation",
    "PLU": "Plugged / choked",
    "SER": "Minor in-service problems",
    "STD": "Structural deficiency",
    "STP": "Fail to stop on demand",
    "UNK": "Unknown",
    "UST": "Spurious stop",
    "VIB": "Vibration",
}

# Failure mechanism codes (ISO 14224 Annex B style).
MECHANISMS: dict[str, str] = {
    "1.0": "Mechanical failure", "1.1": "Leakage", "1.2": "Vibration", "1.3": "Clearance/alignment failure",
    "1.4": "Deformation", "1.5": "Looseness", "1.6": "Sticking",
    "2.0": "Material failure", "2.1": "Cavitation", "2.2": "Corrosion", "2.3": "Erosion", "2.4": "Wear",
    "2.5": "Breakage", "2.6": "Fatigue", "2.7": "Overheating", "2.8": "Burst",
    "3.0": "Instrument failure", "3.1": "Control failure", "3.2": "No signal/indication/alarm",
    "3.3": "Faulty signal/indication/alarm", "3.4": "Out of adjustment", "3.5": "Software failure",
    "3.6": "Common cause/mode failure",
    "4.0": "Electrical failure", "4.1": "Short circuiting", "4.2": "Open circuit", "4.3": "No power/voltage",
    "4.4": "Faulty power/voltage", "4.5": "Earth/isolation fault",
    "5.0": "External influence", "5.1": "Blockage/plugged", "5.2": "Contamination",
    "5.3": "Miscellaneous external influences",
    "6.0": "Miscellaneous", "6.1": "No cause found", "6.2": "Combined causes", "6.3": "Other", "6.4": "Unknown",
}

SEVERITIES = ("critical", "degraded", "incipient", "unknown", "all")
