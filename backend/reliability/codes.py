"""Onesi code lists, modelled on the structure of ISO 14224 (2016).

ISO 14224 is copyrighted. We keep our own schema and our own wording for every label; the short
codes are kept equal to the ISO codes only so customer data already coded that way (SAP and
Maximo catalogues, OREDA) maps without translation. Do not copy definitions or tables from the
standard into this repo. Check the code set against a licensed copy before freezing it.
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
    "AIR": "Instrument reads abnormally",
    "BRD": "Breakdown",
    "ELF": "Leaks fuel outside",
    "ELP": "Leaks process fluid outside",
    "ELU": "Leaks oil, water or other utility outside",
    "ERO": "Output unsteady",
    "FTS": "Will not start",
    "HIO": "Output too high",
    "INL": "Leaks internally",
    "LOO": "Output too low",
    "NOI": "Abnormal noise",
    "OHE": "Runs hot",
    "OTH": "Other",
    "PDE": "A reading is out of range",
    "PLU": "Blocked",
    "SER": "Small in-service problem",
    "STD": "Structural damage",
    "STP": "Will not stop",
    "UNK": "Unknown",
    "UST": "Stops unexpectedly",
    "VIB": "Vibrates",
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
