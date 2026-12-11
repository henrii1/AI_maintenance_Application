"""Profile how a customer actually uses a code field, before anyone maps it."""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

OTHER_PATTERN = re.compile(r"^(oth(er)?|misc(ellaneous)?|general|gen|unknown|unk|n/?a|none|various|see text|zz+|99+)$",
                           re.IGNORECASE)


@dataclass(frozen=True)
class CodeProfile:
    field: str
    total: int
    counts: dict[str, int]
    blank_share: float
    other_share: float          # share of records using a catch-all code
    text_share: float           # share of records with usable free text next to the code
    overloaded: bool            # catch-all or blank codes cover so much that free text must be coded

    def top(self, n: int = 20) -> list[tuple[str, int]]:
        return Counter(self.counts).most_common(n)


def is_catch_all(code: str, label: str = "") -> bool:
    return bool(OTHER_PATTERN.match(code.strip()) or (label and OTHER_PATTERN.match(label.strip())))


def profile_codes(records: Iterable[dict[str, str]], field: str, *, text_field: str | None = None,
                  labels: dict[str, str] | None = None, min_text_chars: int = 15,
                  overloaded_above: float = 0.25) -> CodeProfile:
    labels = labels or {}
    counts: Counter[str] = Counter()
    total = blank = other = text = 0
    for r in records:
        total += 1
        code = (r.get(field) or "").strip()
        if not code:
            blank += 1
        else:
            counts[code] += 1
            if is_catch_all(code, labels.get(code, "")):
                other += 1
        if text_field and len((r.get(text_field) or "").strip()) >= min_text_chars:
            text += 1
    d = max(total, 1)
    return CodeProfile(field, total, dict(counts), blank / d, other / d, text / d,
                       (blank + other) / d > overloaded_above)
